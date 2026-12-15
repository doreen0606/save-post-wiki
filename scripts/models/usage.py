"""Read recorded model calls for the terminal and the Obsidian evidence report."""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from unicodedata import east_asian_width

STAGES = {'classify': '分類', 'learn': '學習筆記', 'inspire': '靈感筆記',
          'synthesize': '主題整合', 'grade': '評分'}
SUBSETS = {'codex': ('cached_input_tokens', 'reasoning_output_tokens'),
           'agy': ('cache_read_tokens', 'thinking_tokens')}


def events(db, stage=None, start=None, end=None):
    sql = "SELECT data FROM audit WHERE kind = 'model_call'"
    params = []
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


def counters(provider, raw):
    if provider not in SUBSETS or not isinstance(raw, dict):
        return {}
    cached, reasoning = SUBSETS[provider]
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
            row.get('request_id')]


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
    lines = [f'已知 tokens {known}  ·  已記錄遠端呼叫 {total.calls}  ·  '
             f'用量回報 {fraction(total.covered, total.calls)}  ·  '
             f'本機快取命中 {fraction(total.hits, total.calls + total.hits)}']
    if not stages:
        return lines[0] + '\n此範圍沒有模型呼叫紀錄。'

    def section(title, headers, data):
        lines.extend(['', ('## ' if markdown else '') + title, table(headers, data, markdown)])

    ranked = sorted(stages.items(), key=lambda pair: (-pair[1].tokens, pair[0]))
    section('階段用量', ['階段', '已知 tokens', '占比', '遠端呼叫', '回報率', '本機命中'],
            [[stage_label(stage), f'{c.tokens:,}' if c.covered else '—',
              f'{c.tokens/total.tokens:.1%}' if c.covered and total.tokens else '—',
              c.calls, fraction(c.covered, c.calls), c.hits] for stage, c in ranked])
    if routes:
        section('請求模型與推理強度',
                ['階段 / 工具 / 模型 / 強度', '呼叫', '輸入', '輸出', '平均輸入', '平均輸出',
                 '快取輸入', '推理', '回報率', '本機命中'],
                [[' / '.join(config), c.calls, c.metric('input'), c.metric('output'),
                  c.metric('input', True), c.metric('output', True), c.metric('cached'),
                  c.metric('reasoning'), fraction(c.covered, c.calls), c.hits]
                 for config, c in sorted(configs.items())])
    if details:
        section('逐筆紀錄', ['UTC', '階段', '結果', '請求路線', '服務回報模型',
                            '主題或來源', '原始用量', '請求識別'], individual)
    return '\n'.join(lines)


def evidence_report(db):
    return '# 模型與用量紀錄（完整歷史）\n\n' + render(
        events(db), routes=True, details=True, markdown=True) + '\n'


def workspace_report(workspace, days, stage, details):
    end = datetime.now(timezone.utc)
    # Large positive windows include all representable UTC history.
    start = end - timedelta(days=days) if days < end.toordinal() else datetime.min.replace(tzinfo=timezone.utc)
    header = f'工作區 {workspace}\nUTC [{start.isoformat()}, {end.isoformat()})\n'
    path = workspace / 'library.sqlite'
    if not path.exists():
        return header + render(())
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        return header + render(events(db, stage, start, end), routes=bool(stage), details=details)
