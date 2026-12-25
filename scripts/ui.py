"""Shared terminal presentation: colors, boxes, prompts and a live area for work in progress."""
import os
import re
import shutil
import sys
import time
from pathlib import Path
from threading import Lock, Thread
from unicodedata import east_asian_width

from scripts.i18n import tr

STYLES = {'bold': '1', 'dim': '2', 'red': '31', 'green': '32', 'yellow': '33', 'cyan': '36', 'title': '1;36'}
SPINNER = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
FRAME_SECONDS = 0.1
BOX_WIDTH = 72
# Narrower terminals wrap the frame rather than squeezing every value into one column.
BOX_MIN_WIDTH = 40


def colored(stream=None):
    stream = stream or sys.stdout
    return stream.isatty() and 'NO_COLOR' not in os.environ and os.environ.get('TERM') != 'dumb'


def paint(text, style, stream=None):
    return f'\033[{STYLES[style]}m{text}\033[0m' if colored(stream) else text


def prompt_paint(text, style):
    """Color for an input() prompt: readline must not count the escape codes as cursor columns."""
    return f'\001\033[{STYLES[style]}m\002{text}\001\033[0m\002' if colored() else text


def enable_line_editing():
    """Let input() move the cursor with the arrow keys, edit typed text and recall earlier answers."""
    try:
        import readline  # noqa: F401 - importing it is what turns editing on for input()
    except ImportError:  # Windows has no readline; typing still works without editing keys
        return False
    return True


def width(text):
    return sum(2 if east_asian_width(char) in 'WF' else 1 for char in text)


def clip(text, size):
    """Cut text to a number of terminal columns, marking the cut with an ellipsis."""
    if width(text) <= size:
        return text
    used, kept = 0, ''
    for char in text:
        used += width(char)
        if used > size - 1:
            break
        kept += char
    return kept + '…'


def pad(text, size):
    return text + ' ' * max(0, size - width(text))


def short_path(path):
    """Show the home folder as ~ so paths fit on one line."""
    text, home = str(path), str(Path.home())
    return '~' + text[len(home):] if text == home or text.startswith(home + os.sep) else text


def section(title, stream=None):
    """A heading that separates the steps of one command."""
    stream = stream or sys.stdout
    print('\n' + paint(f'━━ {title} ━━', 'title', stream), file=stream)


def box(title, rows, size=None, color=None):
    """Frame rows of text; (label, value) pairs line up in two columns."""
    size = size or max(BOX_MIN_WIDTH, min(BOX_WIDTH, shutil.get_terminal_size().columns))
    inner = size - 4
    labels = [row[0] for row in rows if isinstance(row, tuple)]
    label_width = max(map(width, labels), default=0)
    lines = []
    for row in rows:
        if isinstance(row, tuple):
            label, value = row
            indent = ' ' * (label_width + 2)
            for number, part in enumerate(wrap(str(value), inner - len(indent))):
                lines.append((pad(label, label_width) + '  ' if number == 0 else indent) + part)
        else:
            lines.extend(wrap(row, inner))
    top = '┌─ ' + title + ' '
    framed = [top + '─' * max(0, size - width(top) - 1) + '┐']
    framed += ['│ ' + pad(line, inner) + ' │' for line in lines]
    framed.append('└' + '─' * (size - 2) + '┘')
    color = colored() if color is None else color
    return '\n'.join(f'\033[1;36m{row}\033[0m' if color else row for row in framed)


def wrap(text, size):
    """Wrap by terminal columns so Chinese text stays inside a box; English words stay whole."""
    lines = []
    for line in text.split('\n'):
        current = ''
        for token in re.findall(r'[A-Za-z0-9_./:@~-]+ ?|.', line.replace('\t', ' ')):
            if width(current + token.rstrip()) > size and current:
                lines.append(current.rstrip())
                current = ''
            while width(token.rstrip()) > size:  # a path or URL longer than the line
                cut = clip_exact(token, size)
                lines.append(cut)
                token = token[len(cut):]
            current += token
        lines.append(current.rstrip() if current.strip() else current)
    return lines


def clip_exact(text, size):
    used, kept = 0, ''
    for char in text:
        used += width(char)
        if used > size:
            break
        kept += char
    return kept


def ask(question, default=None, when_empty=None):
    """Ask for one value and say what pressing Enter does; return the answer or the default."""
    print(paint('? ', 'cyan') + paint(question, 'bold'))
    if default is not None:
        print(paint(tr('  直接按 Enter 使用：{default}', default=default), 'dim'))
    elif when_empty:
        print(paint(tr('  直接按 Enter {when_empty}', when_empty=when_empty), 'dim'))
    answer = input(prompt_paint('  › ', 'cyan')).strip()
    return answer or default


def next_step(command, why=''):
    print('\n' + paint(tr('下一步  '), 'bold') + paint(command, 'title') + (paint(f'  {why}', 'dim') if why else ''))


class Live:
    """Rows at the bottom of the terminal for requests in progress, redrawn in place.

    Several topics are drafted at once, so each running request owns one row that shows its
    elapsed time; finished lines print above the rows. Without a terminal nothing is animated.
    """

    def __init__(self, stream=None):
        self.fixed = stream
        self.lock = Lock()
        self.tasks = {}
        self.drawn = 0
        self.timer = None

    @property
    def stream(self):
        return self.fixed or sys.stderr

    @property
    def animated(self):
        return self.stream.isatty() and os.environ.get('TERM') != 'dumb'

    def start(self, key, text):
        if not self.animated:
            return
        with self.lock:
            self.tasks[key] = (text, time.monotonic())
            if not self.timer or not self.timer.is_alive():
                self.timer = Thread(target=self.spin, daemon=True)
                self.timer.start()

    def stop(self, key):
        with self.lock:
            if self.tasks.pop(key, None) and not self.tasks:
                self.clear()

    def print(self, line):
        with self.lock:
            self.clear()
            self.stream.write(line + '\n')
            self.draw()
            self.stream.flush()

    def spin(self):
        while True:
            time.sleep(FRAME_SECONDS)
            with self.lock:
                if not self.tasks:
                    return
                self.clear()
                self.draw()
                self.stream.flush()

    def draw(self):
        columns = shutil.get_terminal_size().columns - 1
        frame = SPINNER[int(time.monotonic() / FRAME_SECONDS) % len(SPINNER)]
        rows = []
        for text, started in self.tasks.values():
            seconds = f'  {int(time.monotonic() - started)}s'
            rows.append(paint(frame, 'cyan', self.stream) + ' ' + clip(text, columns - 2 - len(seconds))
                        + paint(seconds, 'dim', self.stream))
        self.stream.write(''.join(row + '\n' for row in rows))
        self.drawn = len(rows)

    def clear(self):
        if self.drawn:
            self.stream.write(f'\r\033[{self.drawn}A\033[J')
            self.drawn = 0


live = Live()
