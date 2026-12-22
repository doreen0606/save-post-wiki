"""Browse, expand and correct classifications from arrow-key menus."""
import os
import re
import shutil
from unicodedata import east_asian_width

from scripts.models import menu
from scripts.notes.intents import HINTS, INTENTS

DONE, CUSTOM = ':done', ':custom'
NOISE = ('translate', 'view activity', 'no replies yet', '翻譯', '查看動態')
URL_LINE = re.compile(r'https?://\S+')
AGE_LINE = re.compile(r'\d+[smhdw]')
COUNT_LINE = re.compile(r'[\d.,]+[KM]?')


def width_of(text):
    return sum(2 if east_asian_width(c) in 'WF' else 1 for c in text)


def wrap(text, width):
    """Wrap by terminal columns so Chinese text stays inside the box."""
    lines = []
    for line in text.split('\n'):
        current = ''
        for char in line.replace('\t', ' '):
            if width_of(current + char) > width:
                lines.append(current)
                current = ''
            current += char
        lines.append(current)
    return lines


def split_parts(source):
    """Return (url, text) for the saved post followed by each same-author reply."""
    author, text = source.get('author', ''), source.get('text', '')
    chunks = re.split(r'\n\n(?=' + re.escape(author) + r'\n)', text) if author else [text]
    parts = []
    for chunk in chunks:
        lines = chunk.strip().split('\n')
        url = lines.pop().strip() if lines and URL_LINE.fullmatch(lines[-1].strip()) else ''
        kept = [line.strip() for line in lines if line.strip() and line.strip().casefold() not in NOISE
                and not line.strip().startswith(('Reply to ', '回覆 ')) and not AGE_LINE.fullmatch(line.strip())]
        # Join the thread position first so its digits are not mistaken for counts.
        body = re.sub(r'(?m)^(\d+)\n/\n(\d+)$', r'（\1/\2）', '\n'.join(kept))
        kept = body.split('\n')
        while kept and COUNT_LINE.fullmatch(kept[-1]):  # like, reply and share counts
            kept.pop()
        body = '\n'.join(kept)
        parts.append((url, body))
    return parts


def box(title, text, width, color):
    inner = width - 4
    top = '┌─ ' + title + ' '
    rows = [top + '─' * max(0, width - width_of(top) - 1) + '┐']
    rows += ['│ ' + line + ' ' * (inner - width_of(line)) + ' │' for line in wrap(text, inner)]
    rows.append('└' + '─' * (width - 2) + '┘')
    return '\n'.join(f'\033[1;36m{row}\033[0m' if color else row for row in rows)


def render(source, decision, confirmed, width, color):
    blocks = []
    for number, (url, body) in enumerate(split_parts(source)):
        label = f'同作者回覆 {number}' if number else '收藏的貼文'
        link = url or (source.get('url', '') if not number else '')
        heading = f'━━ {label} ━━ {link}'.rstrip()
        blocks.append('\n'.join([f'\033[1m{heading}\033[0m' if color else heading, *wrap(body, width)]))
    fields = [('筆記標題', decision['topic']), ('用途', decision['intent']),
              ('歸類理由', decision['reason']), ('引用原文', decision['evidence']),
              ('狀態', '已確認' if confirmed else '待確認')]
    blocks.append(box('AI 決策', '\n'.join(f'{name}：{value}' for name, value in fields), width, color))
    return '\n\n'.join(blocks)


def excerpt(source, limit=40):
    lines = split_parts(source)[0][1].split('\n')
    if source.get('author') and lines[0] == source['author']:
        lines = lines[1:]
    return ' '.join(lines)[:limit]


def browse(lib, training=False):
    """List every classified source; open one to read, confirm or correct it."""
    cursor = None
    while True:
        rows = [(n, s, d, c) for n, (s, d, c) in enumerate(lib.rows(training=training), 1) if d]
        if not rows:
            return
        pending = [s['id'] for _, s, _, c in rows if not c]
        options = [(s['id'], f"{'✓' if c else '○'} {n}. 〔{d['intent']}〕{d['topic']}｜{excerpt(s)}")
                   for n, s, d, c in rows]
        options.append((DONE, f'離開（尚有 {len(pending)} 筆未確認）' if pending else '完成（全部已確認）'))
        if cursor not in pending:
            cursor = pending[0] if pending else DONE
        choice = menu.select('收藏目錄', options, cursor)
        if choice in (None, DONE):
            return
        _, source, decision, confirmed = next(row for row in rows if row[1]['id'] == choice)
        columns = min(shutil.get_terminal_size().columns - 1, 100)
        print('\n' + render(source, decision, confirmed, columns, 'NO_COLOR' not in os.environ) + '\n')
        same = [s['id'] for _, s, d, c in rows if not c and d['topic'] == decision['topic']]
        actions = [('ok', '確認'), ('edit', '修改'), ('back', '返回目錄')]
        if len(same) > 1:
            actions.insert(1, ('topic', f"確認「{decision['topic']}」全部 {len(same)} 則未確認的貼文"))
        action = menu.select('這一筆', actions, 'ok')
        if action == 'ok':
            lib.decide(choice, training=training)
        elif action == 'topic':
            confirm_topic(lib, same, training)
        elif action == 'edit':
            edit(lib, choice, training)
        cursor = choice


def confirm_topic(lib, source_ids, training=False):
    """Confirm every listed source as classified; the caller passes the unconfirmed posts of one topic."""
    for source_id in source_ids:
        lib.decide(source_id, training=training)
    print(f'已確認 {len(source_ids)} 則貼文。')


def pick_value(title, current, known):
    """Offer the current and already used values, plus typing a new one."""
    values = list(dict.fromkeys([current, *sorted(known)]))
    choice = menu.select(title, [(v, v) for v in values] + [(CUSTOM, '自行輸入…')], current)
    if choice == CUSTOM:
        choice = input(f'{title}：').strip()
    return choice or current


def edit(lib, source_id, training):
    rows = lib.rows(training=training)
    old = next(d for s, d, _ in rows if s['id'] == source_id)
    others = [(s, d) for s, d, _ in rows if d and s['id'] != source_id]
    draft, rule, field = dict(old), '', 'topic'
    while True:
        sections = {source_id: '自己獨立一段'}
        sections.update({s['id']: f'併入：{excerpt(s)}' for s, d in others
                         if d['anchor'] == d['id'] and d['topic'] == draft['topic'] and d['intent'] == draft['intent']})
        options = [('topic', f"筆記標題：{draft['topic']}"), ('intent', f"用途：{draft['intent']}"),
                   ('anchor', f"段落：{sections.get(draft['anchor'], '併入其他貼文')}"),
                   ('rule', f"推廣成個人規則：{rule or '（不新增）'}"),
                   ('save', '儲存並確認'), ('cancel', '取消修改')]
        field = menu.select('修改哪一項', options, field)
        if field in (None, 'cancel'):
            return
        if field == 'save':
            try:
                lib.decide(source_id, draft['topic'], draft['intent'], draft['anchor'],
                           rule, training=training)
                return
            except ValueError as exc:
                print(exc)
                continue
        before = (draft['topic'], draft['intent'])
        if field == 'topic':
            draft['topic'] = pick_value('筆記標題', draft['topic'], {d['topic'] for _, d in others})
        elif field == 'intent':
            draft['intent'] = menu.select('用途', [(i, f'{i}：{HINTS[i]}') for i in INTENTS], draft['intent']) or draft['intent']
        elif field == 'anchor':
            draft['anchor'] = menu.select('段落', list(sections.items()), draft['anchor']) or draft['anchor']
        elif field == 'rule':
            rule = input('規則（之後分類都會參考，留空取消）：').strip()
        # A section belongs to one title and intent.
        if before != (draft['topic'], draft['intent']):
            draft['anchor'] = source_id
