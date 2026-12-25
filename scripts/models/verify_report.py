"""Terminal output for route verification: one line per stage, a fix for each failure, a summary."""
from contextlib import contextmanager
import json
import logging

from scripts.i18n import listing, tr
from scripts.models.errors import explain
from scripts.models.usage import STAGES, counters
from scripts.progress import progress
from scripts.ui import live, pad, width

SCORE_CEILINGS = (35, 25, 20, 15, 5)
COMMAND = 'spw'


def route_text(route):
    return ' · '.join(route)


def compact(number):
    return f'{number / 1000:.1f}k' if number >= 1000 else str(number)


def header(count, saving):
    then = tr('全部通過才會儲存新設定。') if saving else tr('不會變更設定。')
    print(tr('測試 {count} 個階段的模型能否正常回應', count=count))
    print(tr('使用內建範例（不含你的收藏），每個階段送出 1 次請求，會用到各 CLI 的方案額度。{then}\n', then=then))


class StageLine:
    """Formats `[n/N] stage  route  status` with columns sized for the whole run."""

    def __init__(self, routes, selected):
        self.total = len(selected)
        self.stage_width = max(width(STAGES[s]) for s in selected)
        self.route_width = max(width(route_text(routes[s])) for s in selected)

    def prefix(self, position, stage, route):
        return (f'[{position}/{self.total}] {pad(STAGES[stage], self.stage_width)}  '
                f'{pad(route_text(route), self.route_width)}  ')


@contextmanager
def quiet_progress():
    """The stage line replaces the generic model-wait messages."""
    level = progress.level
    progress.setLevel(logging.WARNING)
    try:
        yield
    finally:
        progress.setLevel(level)


@contextmanager
def waiting(prefix):
    """Show one live row while a request runs; print nothing extra without a terminal."""
    key = ('verify', prefix)
    live.start(key, prefix + tr('等待回應…'))
    try:
        with quiet_progress():
            yield
    finally:
        live.stop(key)


def outcome(entry):
    seconds = f"{entry['seconds']:.0f}s"
    if entry['status'] != 'passed':
        return f"✗ {seconds} · {failure(entry)[0]}"
    details = []
    values = counters(entry['route'][0], entry.get('usage'))
    if 'input' in values and 'output' in values:
        details.append(f"{compact(values['input'])} → {compact(values['output'])} tokens")
    if 'scores' in entry:
        details.append(tr('範例草稿 {0}/{1}', sum(entry['scores']), sum(SCORE_CEILINGS)))
    return f'✓ {seconds}' + ('  ' + ' · '.join(details) if details else '')


def failure(entry):
    """Map a recorded error to a short reason and a command that addresses it."""
    return explain(entry['stage'], entry['route'], entry.get('error', ''), f"{COMMAND} models test {entry['stage']}")


def stage_result(prefix, entry, verbose):
    print(prefix + outcome(entry))
    if entry['status'] != 'passed':
        print(' ' * 6 + '→ ' + failure(entry)[1])
    if verbose:
        details = {key: entry.get(key) for key in
                   ('utc', 'fixture', 'input_digest', 'cli_version', 'reported_model', 'scores', 'fatal', 'error')
                   if entry.get(key) is not None}
        details['usage'] = entry.get('usage') or {}
        print(' ' * 6 + json.dumps(details, ensure_ascii=False))


def summary(entries, seconds, saving, verbose=False):
    passed = sum(entry['status'] == 'passed' for entry in entries)
    total = len(entries)
    unreported = sorted({e['route'][0] for e in entries
                         if e['status'] == 'passed' and not e.get('reported_model')})
    print()
    if passed == total:
        then = tr('已儲存新設定，之後的指令都會使用。') if saving else tr('目前設定可以使用，未做任何變更。')
        print(tr('全部通過（{passed}/{total}，共 {seconds:.0f} 秒）。{then}', passed=passed, total=total, seconds=seconds, then=then))
    if unreported:
        print(tr('註：{0} 不回報實際使用的模型，無法確認是否被替換。', listing(unreported)))
    if not verbose:
        print(tr('加 --verbose 可看 input digest、時間戳與完整 usage；每次驗證也記錄在工作區 audit。'))
    return tr('{passed}/{total} 通過，設定未變更。', passed=passed, total=total)
