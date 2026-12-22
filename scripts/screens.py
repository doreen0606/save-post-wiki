"""Screens that summarize a workspace: the bare `spw` overview and the end of sync or revise."""
import json
import sqlite3
from contextlib import closing

from scripts.storage.library import passed
from scripts.ui import box, next_step, pad, paint, short_path, width

GROUPS = [('開始', ['setup', 'models', 'calibrate']),
          ('日常', ['sync', 'review', 'revise', 'approve']),
          ('其他', ['feedback', 'decide', 'usage'])]
WHY = {'setup': '設定工作區、筆記庫與語言',
       'sync': '收集收藏並產生草稿',
       'review': '確認每則貼文的分類',
       'revise': '更新或重寫草稿',
       'approve': '發布通過評分的筆記'}


def workspace_rows(workspace):
    """Collection, drafts and vault of a workspace, read without changing it."""
    rows = [('工作區', short_path(workspace))]
    db = workspace / 'library.sqlite'
    if not db.is_file():
        return rows + [('收藏', '還沒有')]
    with closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as con:
        sources = con.execute("""select decision is not null, confirmed from source
            where coalesce(json_extract(data,'$.training'),0)=0
            and coalesce(json_extract(data,'$.example'),0)=0""").fetchall()
        settings = dict(con.execute("select key,value from settings where key in ('preview','vault')").fetchall())
    waiting = sum(1 for classified, confirmed in sources if classified and not confirmed)
    rows.append(('收藏', f'{len(sources)} 則' + (f'，{waiting} 則待確認' if waiting else '')))
    grades = json.loads(settings.get('preview', '{}')).get('grades', {})
    if grades:
        good = sum(1 for grade in grades.values() if passed(grade))
        rows.append(('草稿', f'{len(grades)} 篇，{good} 篇通過評分'))
    vault = json.loads(settings['vault']) if 'vault' in settings else None
    rows.append(('筆記庫', short_path(vault) if vault else '尚未設定'))
    return rows


def home(helps, workspace, step):
    """What `spw` alone prints: where things stand, the next command and every command."""
    print(paint('SavePostWiki', 'title') + paint('  把收藏的貼文整理成 Obsidian 主題筆記', 'dim') + '\n')
    if workspace:
        print(box('目前狀態', workspace_rows(workspace)))
    next_step(f'spw {step}', WHY.get(step, ''))
    print('\n' + paint('指令', 'bold'))
    name_width = max(width(name) for _, names in GROUPS for name in names)
    for group, names in GROUPS:
        for number, name in enumerate(names):
            label = paint(pad(group if number == 0 else '', 6), 'dim')
            print(f'  {label}{paint(pad(name, name_width), "cyan")}  {helps.get(name, "")}')
    print(paint('\n每個指令的選項：spw <指令> -h', 'dim'))


def run_summary(title, rows, unconfirmed):
    """Close sync or revise with the numbers that matter and the next command."""
    print('\n' + box(title, rows))
    if unconfirmed:
        next_step('spw review', '確認分類，完成後執行 spw approve 發布')
    else:
        next_step('spw approve', '發布通過評分的筆記')
