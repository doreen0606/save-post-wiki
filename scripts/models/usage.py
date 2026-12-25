"""Read recorded model calls for the terminal and the Obsidian evidence report."""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from unicodedata import east_asian_width

from scripts.i18n import Labels, tr

STAGES = Labels({'classify': '分類', 'write': '寫筆記', 'synthesize': '主題整合', 'grade': '評分'})
SUBSETS = {'codex': ('cached_input_tokens', 'reasoning_output_tokens'),
           'agy': ('cache_read_tokens', 'thinking_tokens'),
           'claude': ('cache_read_input_tokens', 'thinking_tokens')}


def events(db, stage=None, start=None, end=None, run_id=None):
    sql = "SELECT data FROM audit WHERE kind = 'model_call'"
    params = []
    if run_id:
        sql += " AND json_extract(data, '$.run_id') = ?"
        params.append(run_id)
    if stage:
        sql += " AND json_extract(data, '$.role') = ?"
        params.append(stage)
    for (data,) in db.execute(sql + ' ORDER BY seq', params):
        row = json.loads(data)
        if start is not None:
            try:
                stamp = datetime.fromisoformat(row['utc'].replace('Z', '+00:00'))
            except (ValueError, KeyError):
                continue
            if stamp.tzinfo is None or not start <= stamp < end:
                continue
        yield row


def route_of(row):
    route = row.get('route')
    fields = list(route[:3]) if isinstance(route, list) else []
    return tuple(value or 'unknown' for value in (fields + [None] * 3)[:3])


def claude_usage(raw):
    """Claude reports cache tokens beside input tokens; other providers include them."""
    details = raw.get('output_tokens_details')
    flat = dict(raw, **(details if isinstance(details, dict) else {}))
    if type(raw.get('input_tokens')) is int:
        cache = (raw.get(k) for k in ('cache_creation_input_tokens', 'cache_read_input_tokens'))
        flat['input_tokens'] = raw['input_tokens'] + sum(v for v in cache if type(v) is int and v >= 0)
    return flat


def counters(provider, raw):
    if provider not in SUBSETS or not isinstance(raw, dict):
        return {}
    cached, reasoning = SUBSETS[provider]
    if provider == 'claude':
        raw = claude_usage(raw)
    fields = {'input': 'input_tokens', 'output': 'output_tokens',
              'cached': cached, 'reasoning': reasoning}
    return {name: raw[key] for name, key in fields.items()
            if type(raw.get(key)) is int and raw[key] >= 0}


@dataclass
class Counts:
    calls: int = 0
    hits: int = 0
    covered: int = 0
    sums: Counter = field(default_factory=Counter)
    samples: Counter = field(default_factory=Counter)

    def record(self, hit, values):
        if hit:
            self.hits += 1
            return
        self.calls += 1
        self.covered += int('input' in values or 'output' in values)
        self.sums.update(values)
        self.samples.update(values.keys())

    @property
    def tokens(self):
        return self.sums['input'] + self.sums['output']

    def metric(self, key, average=False):
        if not self.samples[key]:
            return '—'
        if average:
            return f'{self.sums[key] / self.samples[key]:,.1f}'
        return f'{self.sums[key]:,}'


def fraction(part, whole):
    return f'{part}/{whole} ({part / whole:.0%})' if whole else '—'


def stage_label(stage):
    return f'{stage} ({STAGES[stage]})' if stage in STAGES else stage


def details_line(row, route):
    hit = row.get('cache_hit', False)
    status = 'local hit' if hit else row.get('status', 'success')
    return [row.get('utc'), row.get('role'), status, ' / '.join(route),
            row.get('reported_model'), ', '.join(row.get('refs') or []),
            json.dumps(row['usage'], ensure_ascii=False) if row.get('usage') else None,
            row.get('request_id'), row.get('run_id'), row.get('version'), row.get('trigger'),
            row.get('elapsed'), row.get('instruction_sha256'),
            json.dumps(row['chars']) if row.get('chars') else None]


def table(headers, rows, markdown):
    def cell(value):
        return str(value if value is not None and value != '' else '—').replace(
            '\n', ' ').replace('\r', ' ').replace('|', r'\|')
    values = [[cell(value) for value in row] for row in [headers, *rows]]
    if markdown:
        values.insert(1, ['---'] * len(headers))
        return '\n'.join('| ' + ' | '.join(row) + ' |' for row in values)
    def width(value):
        return sum(2 if east_asian_width(char) in ('F', 'W') else 1 for char in value)
    widths = [max(map(width, column)) for column in zip(*values)]
    return '\n'.join('  '.join(value + ' ' * (size - width(value))
                                for value, size in zip(row, widths)).rstrip() for row in values)


def render(rows, *, routes=False, details=False, markdown=False):
    total = Counts()
    stages = defaultdict(Counts)
    configs = defaultdict(Counts)
    individual = []
    for row in rows:
        stage = row.get('role') or 'unknown'
        route = route_of(row)
        values = counters(route[0], row.get('usage'))
        for group in (total, stages[stage], configs[(stage, *route)]):
            group.record(row.get('cache_hit', False), values)
        if details:
            individual.append(details_line(row, route))

    known = f'{total.tokens:,}' if total.covered else '—'
    lines = [tr('已知 tokens {known}  ·  已記錄遠端呼叫 {0}  ·  用量回報 {1}  ·  本機快取命中 {2}', total.calls, fraction(total.covered, total.calls), fraction(total.hits, total.calls + total.hits), known=known)]
    if not stages:
        return lines[0] + tr('\n此範圍沒有模型呼叫紀錄。')

    def section(title, headers, data):
        lines.extend(['', ('## ' if markdown else '') + title, table(headers, data, markdown)])

    ranked = sorted(stages.items(), key=lambda pair: (-pair[1].tokens, pair[0]))
    section(tr('階段用量'), [tr('階段'), tr('已知 tokens'), tr('占比'), tr('遠端呼叫'), tr('回報率'), tr('本機命中')],
            [[stage_label(stage), f'{c.tokens:,}' if c.covered else '—',
              f'{c.tokens/total.tokens:.1%}' if c.covered and total.tokens else '—',
              c.calls, fraction(c.covered, c.calls), c.hits] for stage, c in ranked])
    if routes:
        section(tr('請求模型與推理強度'),
                [tr('階段 / 命令列工具 / 模型 / 強度'), tr('呼叫'), tr('輸入'), tr('輸出'), tr('平均輸入'), tr('平均輸出'),
                 tr('快取輸入'), tr('推理'), tr('回報率'), tr('本機命中')],
                [[' / '.join(config), c.calls, c.metric('input'), c.metric('output'),
                  c.metric('input', True), c.metric('output', True), c.metric('cached'),
                  c.metric('reasoning'), fraction(c.covered, c.calls), c.hits]
                 for config, c in sorted(configs.items())])
    if details:
        section(tr('逐次呼叫紀錄'), ['UTC', tr('階段'), tr('結果'), tr('請求路線'), tr('服務回報模型'),
                            tr('主題或貼文'), tr('原始用量'), tr('請求識別'), tr('執行'), tr('草稿版本'), tr('原因'), tr('秒'), tr('指令 SHA256'), tr('輸入字元')], individual)
    return '\n'.join(lines)


def evidence_report(db):
    return tr('# 模型與用量紀錄（完整歷史）\n\n') + render(
        events(db), routes=True, details=True, markdown=True) + '\n'


def attribution(rows):
    groups = defaultdict(Counts)
    runs = defaultdict(Counts)
    repeats = Counter()
    keys = defaultdict(set)
    chars = Counter()
    instructions = set()
    for row in rows:
        if not row.get('run_id'):
            continue
        topic = row.get('topic') or 'shared batch'
        route = route_of(row)
        values = counters(route[0], row.get('usage'))
        for group in (groups[topic], runs[row['run_id']]):
            group.record(row.get('cache_hit'), values)
        if row.get('cache_hit'):
            continue
        if row.get('key') in keys[topic]:
            repeats[topic] += 1
        keys[topic].add(row.get('key'))
        chars.update(row.get('chars', {}))
        if row.get('instruction'):
            instructions.add((row['instruction'], row['instruction_sha256']))
    if not groups:
        return tr('無可歸屬的呼叫；舊紀錄未保存執行與提示版本。')
    lines = []
    for label, grouped in [(tr('執行'), runs), (tr('主題'), groups)]:
        ranked = sorted(grouped.items(), key=lambda item: -item[1].tokens)
        lines.append(table([label, tr('已知 tokens'), tr('呼叫'), tr('本機命中')],
                           [[key, c.tokens if c.covered else '—', c.calls, c.hits]
                            for key, c in ranked[:10]], False))
    lines.append(tr('相同輸入重送次數 ') + str(sum(repeats.values())))
    lines.append(tr('遠端輸入字元數（文字值，不含 JSON 語法） ') +
                 ', '.join(f'{k}={n}' for k,n in chars.most_common()))
    lines.extend(f'{path}  sha256={sha}' for path,sha in sorted(instructions))
    return '\n'.join(lines)


def run_report(db, stage, details):
    start = db.execute("SELECT data FROM audit WHERE kind='run_start' ORDER BY seq DESC LIMIT 1").fetchone()
    if not start:
        return tr('尚無可追蹤的執行。舊紀錄可用 usage --days 查詢。')
    run = json.loads(start[0])
    run_id = run['run_id']
    rows = list(events(db, stage, run_id=run_id))
    lines = [f"{run['command']}  {run_id}  {run['utc']}"]
    drafts = {}
    reused = []
    outcome = tr('進行中或未寫入結束紀錄')
    for kind, raw in db.execute("""SELECT kind,data FROM audit WHERE kind IN
            ('draft_start','draft_grade','preview_reuse','run_end')
            AND json_extract(data,'$.run_id')=? ORDER BY seq""", (run_id,)):
        item = json.loads(raw)
        if kind == 'run_end':
            outcome = f"{item['outcome']}  {item['elapsed']:.2f}s"
        elif kind == 'preview_reuse':
            reused.append(item['topic'])
        else:
            drafts[item['version']] = item
    lines.extend([outcome, render(rows, routes=bool(stage), details=details),
                  tr('整份草稿重用 {0}：', len(reused)) + ', '.join(sorted(reused))])
    for version, draft in drafts.items():
        accepted = db.execute("""SELECT 1 FROM audit WHERE kind='draft_accepted'
                                AND json_extract(data,'$.version')=? LIMIT 1""", (version,)).fetchone()
        grade = tr('尚無評分')
        if 'scores' in draft:
            grade = f"{draft['scores']} " + ('pass' if draft['passed'] else 'fail')
        lines.append(f"{draft['topic']}  {version}  {draft['trigger']}  {grade}  " +
                     (tr('已發布') if accepted else tr('尚未發布')))
    if rows:
        lines.append(attribution(rows))
    return '\n'.join(lines)


def workspace_report(workspace, days, stage, details, last_run=False):
    end = datetime.now(timezone.utc)
    # Large positive windows include all representable UTC history.
    start = end - timedelta(days=days) if days < end.toordinal() else datetime.min.replace(tzinfo=timezone.utc)
    header = tr('工作區 {workspace}\nUTC [{0}, {1})\n', start.isoformat(), end.isoformat(), workspace=workspace)
    path = workspace / 'library.sqlite'
    if not path.exists():
        return (tr('工作區 {workspace}\n尚無可追蹤的執行。', workspace=workspace) if last_run else header + render(()))
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        if last_run:
            return tr('工作區 {workspace}\n', workspace=workspace) + run_report(db, stage, details)
        rows = list(events(db, stage, start, end))
        summary = render(rows, routes=bool(stage), details=details)
        if details:
            summary += '\n' + attribution(rows)
        return header + summary
