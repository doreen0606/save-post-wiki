"""`spw … -h` and argument errors in the same style as the rest of the interface."""
import argparse
import re
import sys

from scripts.i18n import listing, tr
from scripts.ui import pad, paint, width, wrap

# Option names wider than this put their description on the next line.
HELP_COLUMNS = 26
HELP_WIDTH = 80
# Runnable examples for each command; tests parse every one of them.
EXAMPLES = {
    'spw': ['spw', 'spw sync --limit 5', 'spw --workspace ~/other confirm'],
    'spw setup': ['spw setup', 'spw setup --workspace ~/spw --vault ~/Documents/MyVault --language zh-TW'],
    'spw models': ['spw models', 'spw models preset claude', 'spw models test write grade'],
    'spw models preset': ['spw models preset claude', 'spw models preset beta --verbose'],
    'spw models set': ['spw models set write claude claude-sonnet-5-5 medium'],
    'spw models test': ['spw models test', 'spw models test write grade'],
    'spw calibrate': ['spw calibrate', 'spw calibrate --review'],
    'spw sync': ['spw sync', 'spw sync --limit 5', 'spw sync --csv saved.csv --platform linkedin'],
    'spw usage': ['spw usage', 'spw usage --last-run', 'spw usage --stage write --days 30'],
    'spw confirm': ['spw confirm', 'spw confirm 3', 'spw confirm 3 --intent 靈感 --rule "介面示範都歸為靈感"'],
    'spw rewrite': ['spw rewrite', 'spw rewrite 2 "請註明測試數據的作者"', 'spw rewrite 2 "引用時寫出作者名稱" --keep'],
    'spw publish': ['spw publish', 'spw publish --vault ~/Documents/MyVault'],
    'spw metrics': ['spw metrics', 'spw metrics on'],
}
# argparse writes these errors in English; each becomes a sentence and the help to read.
ERRORS = [
    (r'the following arguments are required: (.+)', '缺少參數：{0}'),
    (r'unrecognized arguments: (.+)', '不認得的參數：{0}'),
    (r"argument (\S+): invalid choice: '?([^'(]*)'? \(choose from (.+)\)", '{0} 不接受「{1}」，可選：{2}'),
    (r'argument (\S+): invalid (?:int|positive) value: (.+)', '{0} 需要正整數，收到的是 {1}'),
    (r'argument (\S+): expected one argument', '{0} 後面需要接一個值'),
    (r'argument (\S+): not allowed with argument (\S+)', '{0} 和 {1} 不能同時使用'),
    (r'argument (\S+): (.+)', '{0}：{1}'),
]
HIDDEN = ('metrics',)


class Parser(argparse.ArgumentParser):
    """ArgumentParser with translated help, aligned options, examples and readable errors."""

    def __init__(self, *args, **kwargs):
        kwargs['add_help'] = False
        super().__init__(*args, **kwargs)
        self.add_argument('-h', '--help', action='help', default=argparse.SUPPRESS, help=tr('顯示這段說明'))

    def format_help(self):
        out = sys.stdout
        lines = [paint(self.prog, 'title', out) + (paint(f'  {self.description}', 'dim', out) if self.description else ''), '']
        usage = re.sub(r'\s+', ' ', self.format_usage().replace('usage: ', '', 1)).strip()
        lines += [paint(tr('用法'), 'bold', out)] + wrap_usage(usage)
        commands = [a for a in self._actions if isinstance(a, argparse._SubParsersAction)]
        positionals = [a for a in self._positionals._group_actions if a not in commands]
        optionals = [a for a in self._actions if a.option_strings and a.help != argparse.SUPPRESS]
        labels = [name(a) for a in positionals + optionals] + [c.dest for a in commands for c in a._choices_actions]
        columns = min(HELP_COLUMNS, max(map(width, labels)) + 2)
        for title, actions in ((tr('參數'), positionals), (tr('選項'), optionals)):
            if actions:
                lines += ['', paint(title, 'bold', out)]
                lines += [row(name(action), describe(action), columns, out) for action in actions]
        for action in commands:
            lines += ['', paint(tr('指令'), 'bold', out)]
            lines += [row(choice.dest, choice.help or '', columns, out) for choice in action._choices_actions]
        if self.prog in EXAMPLES:
            lines += ['', paint(tr('範例'), 'bold', out)]
            lines += ['  ' + paint(example, 'cyan', out) for example in map(tr, EXAMPLES[self.prog])]
        return '\n'.join(lines) + '\n'

    def error(self, message):
        unknown = re.search(r"argument (?:指令|動作|COMMAND|ACTION): invalid choice: '([^']*)' \(choose from (.+)\)", message)
        if unknown:
            choices = [c.strip("'") for c in unknown.group(2).split(', ') if c.strip("'") not in HIDDEN]
            message = tr('沒有「{0}」這個指令，可用的有：{1}', unknown.group(1), listing(choices))
        for pattern, sentence in ([] if unknown else ERRORS):
            found = re.search(pattern, message)
            if found:
                parts = [re.sub(r"'|, ", lambda m: '' if m.group() == "'" else tr('、'), part) for part in found.groups()]
                message = tr(sentence, *parts)
                break
        self.exit(2, tr('{0} {message}\n用法：{1} -h\n', paint("✗", "red", sys.stderr), self.prog, message=message))


def wrap_usage(usage):
    """Break the usage line between options, indenting continuation lines under the command."""
    tokens = re.findall(r'\[[^\]]*\]|\S+', usage)
    head = len(self_prog(tokens))
    lines, current = [], '  ' + ' '.join(tokens[:head])
    indent = ' ' * (width(current) + 1)
    for token in tokens[head:]:
        if width(current) + 1 + width(token) > HELP_WIDTH and current.strip():
            lines.append(current)
            current = indent + token
        else:
            current += ' ' + token
    return lines + [current]


def self_prog(tokens):
    """The command words at the start of a usage line, such as spw models set."""
    head = []
    for token in tokens:
        if token.startswith('[') or not re.fullmatch(r'[a-z]+', token):
            break
        head.append(token)
    return head


def name(action):
    if not action.option_strings:
        return action.metavar or action.dest
    takes_value = action.nargs != 0
    value = action.metavar or ('{' + ','.join(action.choices) + '}' if action.choices else action.dest.upper())
    return ', '.join(action.option_strings) + (f' {value}' if takes_value else '')


def describe(action):
    text = action.help or ''
    if action.choices and not action.option_strings and tr('可選：') not in text:
        text += (tr('；') if text else '') + tr('可選：') + listing(action.choices)
    default = action.default
    if action.option_strings and default not in (None, False, argparse.SUPPRESS) and tr('預設') not in text:
        text += tr('（預設 {default}）', default=default)
    return text


def row(label, text, columns, out):
    """Two aligned columns; a label wider than the column puts its text on the next line."""
    indent = ' ' * (columns + 2)
    parts = wrap(text, HELP_WIDTH - len(indent)) or ['']
    if width(label) + 2 > columns:
        return '  ' + paint(label, 'cyan', out) + '\n' + '\n'.join(indent + part for part in parts)
    first = '  ' + paint(pad(label, columns), 'cyan', out) + parts[0]
    return '\n'.join([first] + [indent + part for part in parts[1:]])


def describe_commands(subparsers):
    """Give each subcommand the one-line help it has in the list, as its own description."""
    for choice in subparsers._choices_actions:
        subparsers.choices[choice.dest].description = choice.help
