"""Arrow-key selection for interactive terminals, using only the standard library."""
import os
import re
import shutil
import sys
import termios
import tty
from unicodedata import east_asian_width

from scripts.i18n import tr
from scripts.ui import paint, width as columns

KEYS = re.compile(rb'\x1b[\[O][A-D]|.', re.DOTALL)
UP = (b'\x1b[A', b'\x1bOA', b'k')
DOWN = (b'\x1b[B', b'\x1bOB', b'j')
CANCEL = (b'q', b'\x1b', b'\x04')


def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get('TERM') != 'dumb'


def clip(text, width):
    """Keep each option on one row so redrawing can count lines."""
    used = 0
    for index, char in enumerate(text):
        used += 2 if east_asian_width(char) in 'WF' else 1
        if used > width:
            return text[:index]
    return text


def choose(title, options, read, write, default=None):
    """Return the chosen value from (value, label) pairs, or None when cancelled."""
    values = [value for value, _ in options]
    at = values.index(default) if default in values else 0
    width = shutil.get_terminal_size().columns - 1
    question = title if title.startswith('? ') else '? ' + title
    hint = clip(tr('{question}（↑↓ 移動，Enter 確認，q 返回）', question=question), width)
    drawn = top = 0
    height = max(3, shutil.get_terminal_size().lines - 3)

    def clear():
        if drawn:
            write(f'\x1b[{drawn}A\x1b[J')

    while True:
        top = min(max(top, at - height + 1), at)
        position = tr('（{0}/{1}）', at + 1, len(options)) if len(options) > height else ''
        rows = [clip(position + hint, width)] + [
            paint('❯ ' + clip(label.replace('\n', ' '), width - 2), 'cyan') if i == at
            else '  ' + clip(label.replace('\n', ' '), width - 2)
            for i, (_, label) in enumerate(options[top:top + height], top)]
        clear()
        write(''.join(row + '\n' for row in rows))
        drawn = len(rows)
        chunk = read()
        for key in KEYS.findall(chunk) if chunk else [b'\x04']:
            if key in UP:
                at = (at - 1) % len(options)
            elif key in DOWN:
                at = (at + 1) % len(options)
            elif key in (b'\r', b'\n'):
                clear()
                write(clip(tr('{question}：', question=question), width) + paint(clip(options[at][1], max(0, width - columns(question) - 2)), 'cyan') + '\n')
                return values[at]
            elif key in CANCEL:
                clear()
                return None


def select(title, options, default=None):
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)

    def write(text):
        sys.stdout.write(text)
        sys.stdout.flush()

    try:
        # cbreak keeps Ctrl-C working and leaves output processing unchanged.
        tty.setcbreak(fd)
        return choose(title, options, lambda: os.read(fd, 32), write, default)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
