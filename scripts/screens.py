"""Screens that summarize a workspace: the bare `spw` overview and the end of sync or rewrite."""
import json
import sqlite3
from contextlib import closing

from scripts.i18n import Labels, tr
from scripts.storage.library import passed
from scripts.ui import box, next_step, pad, paint, short_path, width

GROUPS = [('開始', ['setup', 'models', 'calibrate']),
          ('日常', ['sync', 'confirm', 'rewrite', 'publish']),
          ('其他', ['usage'])]
WHY = Labels({'setup': '設定工作區、筆記庫與語言',
       'sync': '收集收藏並產生草稿',
       'confirm': '確認每則貼文的分類',
       'rewrite': '依意見或評分重寫草稿',
       'publish': '發布通過評分的筆記'})


def workspace_rows(workspace):
    """Collection, drafts and vault of a workspace, read without changing it."""
    rows = [(tr('工作區'), short_path(workspace))]
    db = workspace / 'library.sqlite'
    if not db.is_file():
        return rows + [(tr('收藏'), tr('還沒有'))]
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as con:
        sources = con.execute("""select decision is not null, confirmed from source
            where coalesce(json_extract(data,'$.training'),0)=0
            and coalesce(json_extract(data,'$.example'),0)=0""").fetchall()
        settings = dict(con.execute("select key,value from settings where key in ('preview','vault')").fetchall())
    waiting = sum(1 for classified, confirmed in sources if classified and not confirmed)
    rows.append((tr('收藏'), tr('{0} 則', len(sources)) + (tr('，{waiting} 則待確認', waiting=waiting) if waiting else '')))
    grades = json.loads(settings.get('preview', '{}')).get('grades', {})
    if grades:
        good = sum(1 for grade in grades.values() if passed(grade))
        rows.append((tr('草稿'), tr('{0} 篇，{good} 篇通過評分', len(grades), good=good)))
    vault = json.loads(settings['vault']) if 'vault' in settings else None
    rows.append((tr('筆記庫'), short_path(vault) if vault else tr('尚未設定')))
    return rows


def home(helps, workspace, step):
    """What `spw` alone prints: where things stand, the next command and every command."""
    print(paint('SavePostWiki', 'title') + paint(tr('  把收藏的貼文整理成 Obsidian 主題筆記'), 'dim') + '\n')
    if workspace:
        print(box(tr('目前狀態'), workspace_rows(workspace)))
    next_step(f'spw {step}', WHY.get(step, ''))
    print('\n' + paint(tr('指令'), 'bold'))
    name_width = max(width(name) for _, names in GROUPS for name in names)
    group_width = max(width(tr(group)) for group, _ in GROUPS) + 2
    for group, names in GROUPS:
        for number, name in enumerate(names):
            label = paint(pad(tr(group) if number == 0 else '', group_width), 'dim')
            print(f'  {label}{paint(pad(name, name_width), "cyan")}  {helps.get(name, "")}')
    print(paint(tr('\n每個指令的選項：spw <指令> -h'), 'dim'))


def run_summary(title, rows, unconfirmed):
    """Close sync or rewrite with the numbers that matter and the next command."""
    print('\n' + box(title, rows))
    if unconfirmed:
        next_step('spw confirm', tr('確認分類，完成後執行 spw publish 發布'))
    else:
        next_step('spw publish', tr('發布通過評分的筆記'))
