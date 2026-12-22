"""Terminal output for route verification: one line per stage, a fix for each failure, a summary."""
from contextlib import contextmanager
import json
import logging
import sys
import time
from threading import Event, Thread
from unicodedata import east_asian_width

from scripts.models.usage import STAGES, counters
from scripts.progress import progress

SPINNER = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
SCORE_CEILINGS = (35, 25, 20, 15, 5)
COMMAND = 'spw'


def width(text):
    return sum(2 if east_asian_width(ch) in 'WF' else 1 for ch in text)


def pad(text, size):
    return text + ' ' * max(0, size - width(text))


def route_text(route):
    return ' · '.join(route)


def compact(number):
    return f'{number / 1000:.1f}k' if number >= 1000 else str(number)


def header(count, saving):
    then = '全部通過才會儲存新設定。' if saving else '不會變更設定。'
    print(f'測試 {count} 個階段的模型能否正常回應')
    print(f'使用內建範例（不含你的收藏），每個階段送出 1 次請求，會用到各 CLI 的方案額度。{then}\n')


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
    """Animate one stderr line while a request runs; print nothing extra without a terminal."""
    if not sys.stderr.isatty():
        with quiet_progress():
            yield
        return
    start, done = time.monotonic(), Event()

    def spin():
        frame = 0
        while not done.wait(0.1):
            elapsed = int(time.monotonic() - start)
            sys.stderr.write(f'\r{prefix}{SPINNER[frame % len(SPINNER)]} 等待回應… {elapsed}s')
            sys.stderr.flush()
            frame += 1

    timer = Thread(target=spin, daemon=True)
    timer.start()
    try:
        with quiet_progress():
            yield
    finally:
        done.set()
        timer.join()
        sys.stderr.write('\r\033[K')
        sys.stderr.flush()


def outcome(entry):
    seconds = f"{entry['seconds']:.0f}s"
    if entry['status'] != 'passed':
        return f"✗ {seconds} · {failure(entry)[0]}"
    details = []
    values = counters(entry['route'][0], entry.get('usage'))
    if 'input' in values and 'output' in values:
        details.append(f"{compact(values['input'])} → {compact(values['output'])} tokens")
    if 'scores' in entry:
        details.append(f"範例草稿 {sum(entry['scores'])}/{sum(SCORE_CEILINGS)}")
    return f'✓ {seconds}' + ('  ' + ' · '.join(details) if details else '')


def failure(entry):
    """Map a recorded error to a short reason and a command that addresses it."""
    stage = entry['stage']
    provider, model, effort = entry['route']
    error = entry.get('error', '')
    change = f'{COMMAND} models set {stage} {provider} <模型 ID> <effort>'
    retry = f'{COMMAND} models test {stage}'
    table = [
        ('Install the', f'找不到 {provider} CLI', f'安裝並登入 {provider} CLI，再執行：{retry}'),
        ('Sign in', f'{provider} CLI 尚未登入', f'登入 {provider} CLI，再執行：{retry}'),
        ('Select a supported effort', f'不支援推理強度 {effort}', f'換一個 effort：{change}'),
        ('account access', '帳號無法使用此模型', f'換一個模型：{change}'),
        ('model identifier', '帳號無法使用此模型，或模型 ID 不正確', f'換一個模型：{change}'),
        ('quota', '額度不足或達到速率限制', f'稍後再執行：{retry}'),
        ('connection', '網路連線失敗', f'確認連線後再執行：{retry}'),
        ('timed out', '等候逾時', f'稍後重試，或換較低的 effort：{change}'),
        ('Invalid stage output', '回應格式不符', f'換一個模型或提高 effort：{change}'),
        ('different model', '服務回報的模型與設定不同', f'確認模型 ID：{change}'),
        ('Could not run', f'無法執行 {provider} CLI', f'確認安裝與權限，再執行：{retry}'),
    ]
    for key, reason, fix in table:
        if key in error:
            return reason, fix
    return f'{provider} 執行失敗', f'確認 {provider} CLI 可正常使用，再執行：{retry}'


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
        then = '已儲存新設定，之後的指令都會使用。' if saving else '目前設定可以使用，未做任何變更。'
        print(f'全部通過（{passed}/{total}，共 {seconds:.0f} 秒）。{then}')
    if unreported:
        print(f"註：{'、'.join(unreported)} 不回報實際使用的模型，無法確認是否被替換。")
    if not verbose:
        print('加 --verbose 可看 input digest、時間戳與完整 usage；每次驗證也記錄在工作區 audit。')
    return f'{passed}/{total} 通過，設定未變更。'
