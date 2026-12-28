#!/usr/bin/env python3
"""Collect bookmarks, calibrate preferences, confirm classifications, rewrite drafts and publish."""
import argparse
from contextlib import closing, contextmanager, ExitStack
from scripts.i18n import DEFAULT_LANGUAGE, LANGUAGES, Labels, listing, metavar, set_language, tr, workspace_language
from scripts.models.runs import workflow, utc
import fcntl
from tempfile import NamedTemporaryFile
import json
import sqlite3
import os
from pathlib import Path
import sys

from scripts.models.usage import STAGES, workspace_report
from scripts.notes.intents import INTENTS, parse_intent
from scripts.cli_help import Parser, describe_commands
from scripts.progress import done, enable_progress, heading, progress, warn
from scripts.screens import WHY, home, run_summary
from scripts.ui import ask, box, clip, enable_line_editing, live, pad, paint, prompt_paint, short_path, next_step as show_next
from scripts.models.commands import add_parser as add_models_parser, route_args
from scripts.models.presets import require_clis, requirement
from scripts.models.errors import StageFailure
from scripts.storage.library import Library, ROOT, atomic, clean_name, digest, passed
from scripts.collection.sources import read_csv, threads_pages, x_pages
from scripts.models import menu
from scripts.notes.rewrite import add_feedback, collect, topic_for
from scripts.notes.writing import export_preview, fingerprint, groups, make_preview, render

def examples(n):
    for i,(_,raw) in enumerate(json.loads((ROOT/'examples.json').read_text())[:n],1):
        yield {'id':f'example:{i}','text':raw,'author':'校準示例','url':'#example-'+str(i),'coverage':'公開合成示例','date':'','example':True}

def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(tr('請輸入大於 0 的整數'))
    return number


# What survives a failed model stage and the command that continues from there.
RESUME = Labels({
    'sync': '收集到的貼文都已保存。處理後執行 spw rewrite，會接續分類與產生草稿，不會重新抓取收藏；已完成的主題會直接重用。',
    'rewrite': '處理後再執行 spw rewrite，已完成的主題會直接重用，不會重新送出。',
    'calibrate': '校準樣本都已保存。處理後再執行 spw calibrate，會接續分類，不會重新抓取。',
})

@contextmanager
def resumable(command):
    """Add how to continue to a model stage failure, once."""
    try:
        yield
    except StageFailure as exc:
        if getattr(exc, 'resume', False): raise
        failure = StageFailure(f'{exc}\n{RESUME[command]}')
        failure.resume = True
        raise failure from exc.__cause__

def calibrate(lib, args):
    """Store training sources separately from the collection and its drafts."""
    if getattr(args, 'review', False):
        return guided_review(lib, training=True)
    pending = [s for s,d,c in lib.rows(training=True) if not c]
    if not pending or args.csv:
        heading(tr('收集校準樣本 · ') + (tr('CSV 匯入') if args.csv else PLATFORMS[args.platform]))
        samples = {}
        with closing(pages(lib, args, full=True)) as batches:
            for batch, end in batches:
                for source in batch:
                    if source['text']:
                        sample = dict(source, id='training:' + source['id'], training=True)
                        samples[sample['id']] = sample
                    if len(samples) == 10:
                        break
                if len(samples) == 10 or end:
                    break
        lib.add(samples.values())
        done(tr('取得 {0} 則校準樣本，只用來學習你的分類偏好，不會發布', len(samples)))
    with resumable('calibrate'):
        lib.classify(training=True)
    guided_review(lib, training=True)


def guided_review(lib, training=False):
    if menu.interactive():
        from scripts.notes.review import browse
        browse(lib, training=training)
    else:
        typed_review(lib, training)
    done(tr('確認結束，進度已保存'))
    step = 'sync' if training else next_step(lib.path)
    show_next(f'spw {step}', WHY.get(step, ''))


def confirm_post(lib, args):
    """Confirm one post, or change its classification and confirm it, without a menu."""
    rows=lib.rows()
    if args.number>len(rows) or not rows[args.number-1][1]:
        raise ValueError(tr('請使用驗收頁上已分類貼文的編號。'))
    before=rows[args.number-1][1]
    lib.decide(rows[args.number-1][0]['id'],args.topic,args.intent,args.anchor,args.rule)
    after=lib.rows()[args.number-1][1]
    verb=tr('已確認') if after==before else tr('已修改並確認')
    print(paint('✓','green')+tr(' {verb}第 {0} 則：{1}／{2}', args.number, tr(after['intent']), after['topic'], verb=verb))
    if lib.get('preview') and lib.get('preview',{}).get('fingerprint')==fingerprint(lib):
        export_preview(lib)
    else:
        show_next('spw rewrite', tr('分類改了，更新草稿'))

def typed_review(lib, training=False):
    while True:
        pending=[(n,s,d) for n,(s,d,c) in enumerate(lib.rows(training=training),1) if d and not c]
        if not pending: break
        n,s,d=pending[0]
        print(tr('\n第 {n} 則\u3000{0}／{1}\n{2}\n\n歸類理由：{3}', tr(d['intent']), d['topic'], s['text'], tr(d['reason']), n=n))
        same=[x['id'] for x,y,c in lib.rows(training=training) if y and not c and y['topic']==d['topic']]
        topic_hint=tr('，t 確認「{0}」全部 {1} 則', d['topic'], len(same)) if len(same)>1 else ''
        answer=input(tr('? 確認：Enter 確認，e 修改{topic_hint}，q 儲存離開：', topic_hint=topic_hint)).strip().lower()
        if answer=='q':
            print(tr('進度已保存。'))
            break
        if answer=='e':
            target=input(tr('筆記標題（Enter 沿用）：')).strip()
            intent=input(tr('用途〔{0}〕（Enter 沿用）：', tr('／').join(map(tr, INTENTS)))).strip()
            if intent:
                try: intent=parse_intent(intent)
                except argparse.ArgumentTypeError: continue
            anchor=input(tr('若要併入其他貼文的段落，輸入該貼文 ID（Enter 略過）：')).strip()
            rule=input(tr('只在你希望推廣成個人偏好時輸入規則：')).strip()
            lib.decide(s['id'],target,intent,anchor,rule,training=training)
        elif answer=='t' and len(same)>1:
            from scripts.notes.review import confirm_topic
            confirm_topic(lib,same,training)
        elif not answer: lib.decide(s['id'],training=training)
        else:
            print(tr('請按 Enter，或輸入 e、t、q。') if len(same)>1 else tr('請按 Enter，或輸入 e / q。'))

def pages(lib,args,full=False):
    if args.csv:
        def csv_page():
            with closing(read_csv(args.csv,args.platform,args.account)) as rows:
                yield rows, 'complete'
        return csv_page()
    if args.platform=='threads':
        known=set() if full or args.full or not lib.get('checkpoint:threads:'+args.account) else {s['id'] for s,_,_ in lib.rows() if not s.get('retry_detail')}
        limit=getattr(args,'limit',None)
        if limit: known={s['id'] for s,_,_ in lib.rows() if not s.get('retry_detail')}
        return threads_pages(lib.path/('browser-'+digest(args.account)[:16]),args.account,known,limit)
    if args.platform=='x':
        token=os.environ.get('X_USER_TOKEN')
        if not token or args.account=='local': raise ValueError(tr('讀取 X 收藏需要 X API 權杖與使用者 ID：先設定環境變數 X_USER_TOKEN，再執行 spw sync --platform x --account <你的 X 使用者 ID>。'))
        return x_pages(token,args.account)
    raise ValueError(tr('LinkedIn 只能用 CSV 匯入：執行 spw sync --platform linkedin --csv <檔案路徑>。CSV 至少要有 url（或「原文連結」）欄。'))

def sync(lib,args):
    if not lib.has_preferences() and not args.skip_calibrate:
        while True:
            choice = input(prompt_paint('? ','cyan')+tr('尚無個人分類偏好。輸入 y 使用預設分類，或 c 開始校準，q 離開：')).strip().lower()
            if choice in ('yes', 'y'):
                break
            if choice in ('c', 'calibrate'):
                return calibrate(lib, args)
            if choice == 'q':
                return
    key='checkpoint:'+args.platform+':'+args.account
    previous=lib.get(key,[])
    known={s['id'] for s,_,_ in lib.rows()}
    partial={s['id'] for s,_,_ in lib.rows() if s.get('retry_detail') and s['id'].startswith(f'{args.platform}:{args.account}:')}
    encountered=[]; seen=set(); old_count=0; state=None; added=0
    limit=getattr(args,'limit',None); taken=0
    heading(tr('收集收藏 · ') + (tr('CSV 匯入') if args.csv else PLATFORMS[args.platform]))
    iterator=pages(lib,args)
    def keep(s):
        new=lib.add([s])
        if new: show_post(added+1, s)
        return len(new)
    try:
        for batch,end in iterator:
            for s in batch:
                if s['id'] in seen: continue
                seen.add(s['id']); encountered.append(s['id'])
                old_count=old_count+1 if s['id'] in known else 0
                fresh=s['id'] not in known or s['id'] in partial
                if limit:
                    if fresh:
                        added+=keep(s); taken+=1
                        if taken>=limit: end='limit'; break
                elif fresh or not previous or args.full or args.csv:
                    added+=keep(s)
            if batch:
                live.start('scan', tr('掃描收藏 · 已看過 {0} 則', len(seen)))
            if end: state=end; break
            if not args.full and previous and set(previous)<=seen and partial<=seen and old_count>=len(previous):
                state='checkpoint'; break
    finally:
        live.stop('scan')
        if hasattr(iterator,'close'): iterator.close()
    if not state: raise ValueError(tr('收藏沒有讀完就停止了。已讀到的貼文都已保存，再執行一次 spw sync 會補上其餘的。'))
    with lib.db:
        # A limited run leaves older posts unread, so it must not move the stop point.
        if state!='limit': lib.put(key,encountered[:10])
        lib.audit('sync',{'source':key,'seen':len(seen),'changed':added,'state':state})
    done(tr('看過 {0} 則收藏，新增或更新 {added} 則', len(seen), added=added) + (tr('（{0}）', STOPS[state]) if state in STOPS else ''))
    missing=[s for s,_,_ in lib.rows() if not s['text']]
    if missing: warn(tr('{0} 則貼文讀不到內文，先不分類：', len(missing)) + listing((s['url'] for s in missing)))
    with resumable('sync'):
        lib.classify()
        if not groups(lib):
            print(tr('目前沒有可產生草稿的貼文。'))
            return
        make_preview(lib, allow_redraft=args.allow_redraft, command='sync')
    draft_summary(lib, tr('同步完成'), [(tr('新增收藏'), tr('{added} 則', added=added))])
    report_incomplete(lib,'sync')

def publishable(lib, topics, grades):
    """Split topics into those ready to publish and the reason each other one waits."""
    pending={}
    for s,d,c in lib.rows():
        if d and not s['example'] and s['text'] and not c: pending[d['topic']]=pending.get(d['topic'],0)+1
    held=lib.get('preview',{}).get('held',{})
    incomplete=lib.get('preview',{}).get('incomplete',{})
    ready,waiting=[],{}
    for topic in topics:
        if topic in incomplete or topic not in grades: waiting[topic]=tr('上次沒有完成，執行 spw rewrite 繼續')
        elif not passed(grades[topic]): waiting[topic]=tr('評分未通過，執行 spw rewrite 重寫')
        elif topic in held: waiting[topic]=tr('依你的意見重寫的新版未通過評分，執行 spw rewrite 再試一次')
        elif topic in pending: waiting[topic]=tr('還有 {0} 則貼文未確認，執行 spw confirm', pending[topic])
        else: ready.append(topic)
    return ready,waiting

def draft_summary(lib, title, rows=()):
    """After drafting: how many topics passed grading, where to read them, and what to run next."""
    preview=lib.get('preview',{})
    incomplete=preview.get('incomplete',{})
    grades={t:g for t,g in preview.get('grades',{}).items() if t not in incomplete}
    topics=groups(lib,examples=False)
    failed=[t for t in topics if t in grades and not passed(grades[t])]
    line=tr('{0} 篇通過評分', sum(1 for t in topics if t in grades)-len(failed))
    if failed: line+=tr('，{0} 篇未通過（{1}，可用 spw rewrite 重寫）', len(failed), listing(failed))
    unfinished=[t for t in topics if t in incomplete]
    if unfinished: line+=tr('，{0} 篇未完成（{1}）', len(unfinished), listing(unfinished))
    unconfirmed=sum(1 for s,d,c in lib.rows() if d and not s['example'] and s['text'] and not c)
    rows=[*rows, (tr('草稿'), line), (tr('待確認'), tr('{unconfirmed} 則貼文', unconfirmed=unconfirmed)), (tr('驗收頁'), short_path(export_preview(lib)))]
    run_summary(title, rows, unconfirmed)

def report_incomplete(lib, command):
    """After the finished notes are saved and summarized, end with the reasons the others stopped."""
    reasons=[r for r in dict.fromkeys(lib.get('preview',{}).get('incomplete',{}).values()) if r]
    if reasons:
        with resumable(command): raise StageFailure('\n'.join(reasons))

def choose_language(current):
    """Pick the interface and note language with arrow keys, or by typing when there is no full terminal."""
    if menu.interactive():
        return menu.select('語言 / Language', list(LANGUAGES.items()), current) or current
    answer = ask('語言 / Language: zh-TW, en', current)
    if answer not in LANGUAGES: raise ValueError(tr('語言只接受 zh-TW 或 en，請重新執行 spw setup。'))
    return answer

PLATFORMS={'threads':'Threads','x':'X','linkedin':'LinkedIn'}
# Why collection stopped, in the reader's words.
STOPS=Labels({'complete':'已讀到最後一則','visible-bottom':'已捲到收藏頁底部','limit':'達到 --limit 上限','checkpoint':'已接上次同步的位置'})
EXCERPT_COLUMNS=24
AUTHOR_COLUMNS=14

def show_post(number, source):
    """One line per collected post, so the reader can follow which post is being read."""
    from scripts.notes.review import excerpt
    author=source.get('author') or ''
    text=clip(excerpt(source, 80) or source.get('url',''), EXCERPT_COLUMNS)
    progress.info('  %s  %s  %s', paint(f'{number:>3}', 'dim', live.stream), paint(pad('@'+author if author else '', AUTHOR_COLUMNS), 'cyan', live.stream), text)

def next_step(workspace):
    """The command a returning user most likely needs, read without changing the workspace."""
    db=workspace.expanduser()/'library.sqlite'
    if not db.is_file(): return 'sync'
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as con:
        rows=con.execute("""select confirmed from source where decision is not null
            and coalesce(json_extract(data,'$.training'),0)=0 and coalesce(json_extract(data,'$.example'),0)=0""").fetchall()
        settings=dict(con.execute("select key,value from settings where key in ('preview','draft_pending')").fetchall())
        approved=con.execute("select data from audit where kind='approved' order by seq desc limit 1").fetchone()
    if not rows: return 'sync'
    if not all(c for (c,) in rows): return 'confirm'
    preview=json.loads(settings.get('preview','{}'))
    if json.loads(settings.get('draft_pending','false')) or preview.get('held') or preview.get('incomplete') or not all(passed(g) for g in preview.get('grades',{}).values()):
        return 'rewrite'
    if approved and json.loads(approved[0]).get('fingerprint')==preview.get('fingerprint'): return 'sync'
    return 'publish'

def publish(lib,vault):
    """Publish every topic that passed grading and whose posts are all confirmed; list the rest."""
    p=lib.get('preview',{})
    if lib.get('draft_pending'):
        raise ValueError(tr('還有意見尚未套用，請先執行 spw rewrite。'))
    if not any(d and not s['example'] for s,d,_ in lib.rows()):
        raise ValueError(tr('還沒有可發布的筆記，請先執行 spw sync。'))
    if fingerprint(lib)!=p.get('fingerprint'):
        raise ValueError(tr('分類或語言在草稿產生後有變動，請先執行 spw rewrite 更新草稿。'))
    topics=groups(lib,examples=False)
    ready,waiting=publishable(lib,topics,p['grades'])
    if not ready:
        raise ValueError(tr('目前沒有可發布的筆記：\n')+'\n'.join(tr('- {t}：{why}', t=t, why=why) for t,why in waiting.items()))
    names={t:clean_name(t)+'.md' for t in topics}
    files={names[t]:render(p.get('titles',{}).get(t,t),topics[t],p['sections'],p.get('abstracts',{}).get(t),lib.get('language','zh-TW')) for t in ready}

    dest=Path(vault).resolve()/'收藏知識庫'
    saved=lib.get('published:'+str(dest),{})
    conflicts=[]
    for name,value in files.items():
        path=dest/name
        if path.exists() and path.read_text()!=value and digest(path.read_text())!=saved.get(name):
            atomic(lib.path/'conflicts'/name,value)
            conflicts.append(name)
    if conflicts: raise ValueError(tr('這些筆記在筆記庫裡被手動改過，沒有覆蓋：')+listing(conflicts)+tr('。新版放在 {0}。要採用新版，把它複製到筆記庫覆蓋原檔再執行 spw publish；想保留的修改請執行 spw rewrite，選這篇筆記寫下要怎麼改。', lib.path/"conflicts"))
    # A topic that still exists but is not ready keeps its published version.
    for name,prior_hash in saved.items():
        path=dest/name
        if name not in names.values() and path.is_file() and digest(path.read_text())==prior_hash:
            archived=lib.path/'publication-history'/prior_hash/name
            archived.parent.mkdir(parents=True,exist_ok=True)
            archived.write_text(path.read_text())
            path.unlink()
    for name,value in files.items(): atomic(dest/name,value)
    kept={n:h for n,h in saved.items() if n in names.values() and n not in files}
    with lib.db:
        lib.put('published:'+str(dest),dict(kept,**{k:digest(v) for k,v in files.items()}))
        lib.put('vault',str(vault))
        lib.put('one_time_feedback',{t:v for t,v in lib.get('one_time_feedback',{}).items() if t not in ready})
        lib.put('preview',dict(p,applied_feedback={t:v for t,v in p.get('applied_feedback',{}).items() if t not in ready}))
        for topic in ready:
            version = p.get('versions', {}).get(topic)
            if version and files[names[topic]] == p.get('drafts', {}).get(topic):
                lib.audit('draft_accepted', {'version': version, 'utc': utc()})
        lib.audit('approved',{'fingerprint':p['fingerprint'],'rules':lib.get('rules',[]),'destination':str(dest),'topics':ready})
    print('\n'+box(tr('發布完成'),[(tr('已發布'),tr('{0} 篇筆記', len(ready))),(tr('位置'),short_path(dest))]))
    for topic,why in waiting.items():
        print(paint('!','yellow')+tr(' 未發布：{topic}（{why}）', topic=topic, why=why))
    step=next_step(lib.path)
    show_next(f'spw {step}', WHY.get(step, ''))

def metrics(lib, switch=None):
    """Compare the classifier with and without personal preferences against what the reader confirmed."""
    if switch:
        with lib.db: lib.put('measure_baseline', switch=='on')
        print(tr('量測已開啟：之後有個人偏好時，每次分類會多送一次不帶偏好的請求，用來比較。') if switch=='on'
              else tr('量測已關閉，分類不再多送比較用的請求。已記錄的比較結果仍會保留。'))
        return
    records={d['id']:d for (data,) in lib.db.execute("select data from audit where kind='baseline' order by seq") for d in json.loads(data)}
    compared=0; totals=dict(預設用途=0,個人化用途=0,預設標題=0,個人化標題=0)
    for src,current,c in lib.rows():
        if not c or src['id'] not in records: continue
        initial=json.loads(lib.db.execute('select initial from source where id=?',(src['id'],)).fetchone()[0])
        for label,pred in [('預設',records[src['id']]),('個人化',initial)]:
            totals[label+'用途']+=int(current['intent']==pred['intent'])
            totals[label+'標題']+=int(current['topic']==pred['topic'])
        compared+=1
    state=tr('開啟') if lib.get('measure_baseline',False) else tr('關閉（spw metrics on 開啟）')
    print(tr('量測：{state}', state=state))
    if not compared:
        print(tr('還沒有可比較的貼文：需要在量測開啟時分類、再經你確認的貼文。'))
        return
    print(tr('已確認、可比較的貼文：{compared} 則', compared=compared))
    for field,label in (('用途',tr('用途')),('標題',tr('標題'))):
        print(tr('{field}吻合：預設 {0}/{compared} → 個人化 {1}/{compared}', totals['預設'+field], totals['個人化'+field], field=label, compared=compared))

def option_value(arguments, name):
    """The value given to an option anywhere on the command line, or None."""
    for at, argument in enumerate(arguments):
        if argument.startswith(name+'='): return argument[len(name)+1:]
        if argument==name and at+1<len(arguments): return arguments[at+1]
    return None

def startup_language(arguments, workspace):
    """The language to show before arguments are parsed, because help and parser errors need it too."""
    chosen=option_value(arguments,'--language')
    if 'setup' in arguments and chosen in LANGUAGES: return chosen
    named=option_value(arguments,'--workspace')
    if named: workspace=Path(named)
    return (workspace_language(workspace) if workspace else None) or DEFAULT_LANGUAGE

def main():
    config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'savepostwiki'/'workspace'
    saved_workspace = Path(config.read_text().strip()) if config.is_file() else None
    set_language(startup_language(sys.argv[1:], saved_workspace))
    parser=Parser(prog='spw',description=tr('把收藏的貼文整理成 Obsidian 主題筆記'))
    parser.add_argument('--workspace',type=Path,metavar=metavar('路徑'),help=tr('這次改用另一個工作區；要放在指令名稱前面'))
    commands=parser.add_subparsers(dest='command',metavar=metavar('指令'))
    setup=commands.add_parser('setup',help=tr('設定預設工作區、筆記庫與語言'))
    setup.add_argument('--workspace',type=Path,dest='default_workspace',metavar=metavar('路徑'),help=tr('設為之後指令的預設工作區'))
    setup.add_argument('--vault',type=Path,metavar=metavar('路徑'),help=tr('發布筆記的 Obsidian 筆記庫'))
    setup.add_argument('--language',choices=['zh-TW','en'],help=tr('介面與筆記的語言（預設 zh-TW）'))
    add_models_parser(commands)
    for cmd in ['calibrate','sync']:
        p=commands.add_parser(cmd,help=tr('用幾則收藏教它你的分類偏好') if cmd=='calibrate' else tr('收集收藏並產生草稿'))
        p.add_argument('--csv',type=Path,metavar=metavar('檔案'),help=tr('從 CSV 匯入；省略時從平台讀取收藏'))
        p.add_argument('--platform',choices=['threads','x','linkedin'],default='threads',metavar=metavar('平台'),help=tr('收藏來自哪個平台：threads、x 或 linkedin'))
        p.add_argument('--account',default='local',metavar=metavar('帳號'),help=tr('帳號標籤，每個帳號有自己的瀏覽器登入；讀 X 時填 X 使用者 ID'))
        p.set_defaults(full=False, limit=None, review=False)
        if cmd=='calibrate':
            p.add_argument('--review',action='store_true',help=tr('重新開啟已分類的校準樣本，不抓取也不呼叫模型'))
        if cmd=='sync':
            p.add_argument('--full',action='store_true',help=tr('重新掃描全部收藏，不在上次同步的位置停下'))
            p.add_argument('--skip-calibrate',dest='skip_calibrate',action='store_true',help=tr('尚未校準也直接同步，使用預設分類'))
            p.add_argument('--allow-redraft',action='store_true',help=tr('允許重新產生大量既有草稿，不再詢問'))
            p.add_argument('--limit',type=positive,metavar='N',help=tr('本次最多處理 N 則新貼文'))
    # Hidden from help: a measurement for calibration research, not an everyday command.
    commands.add_parser('metrics',description=tr('比較有無個人偏好時的分類結果')).add_argument('switch',nargs='?',choices=['on','off'],help=tr('開啟或關閉量測；省略時顯示結果'))
    usage = commands.add_parser('usage', help=tr('查看已記錄的模型用量與快取命中率'))
    window = usage.add_mutually_exclusive_group()
    window.add_argument('--last-run', action='store_true', help=tr('最近一次校準、同步或重寫的用量及草稿結果'))
    window.add_argument('--days', type=int, default=7, metavar=metavar('天數'), help=tr('最近幾天（預設 7）'))
    usage.add_argument('--stage', choices=STAGES, help=tr('比較指定階段的模型與推理強度'))
    usage.add_argument('--details', action='store_true', help=tr('列出篩選後的個別呼叫與快取命中'))
    confirm=commands.add_parser('confirm',help=tr('確認或修改每則貼文的分類，不呼叫模型'))
    confirm.add_argument('number',nargs='?',type=positive,metavar=metavar('貼文編號'),help=tr('驗收頁上的貼文編號：確認這一則，或搭配下面的選項修改它；省略時從清單逐則確認'))
    confirm.add_argument('--topic',metavar=metavar('標題'),help=tr('改成這個筆記標題'))
    confirm.add_argument('--intent',type=parse_intent,metavar=metavar('用途'),help=tr('改成這個用途：')+listing(map(tr,INTENTS)))
    confirm.add_argument('--anchor',metavar=metavar('貼文 ID'),help=tr('併入這則貼文所在的段落'))
    confirm.add_argument('--rule',metavar=metavar('規則'),help=tr('同時記下一條分類規則，之後分類都會參考'))
    confirm.add_argument('--restart',action='store_true',help=tr('把所有貼文改回未確認，重新確認'))
    rewrite=commands.add_parser('rewrite',help=tr('依你的意見重寫筆記，並重寫有變動或未通過評分的筆記'))
    rewrite.add_argument('number',nargs='?',type=positive,metavar=metavar('筆記編號'),help=tr('驗收頁「筆記」表格的編號；省略時在終端機裡從清單選'))
    rewrite.add_argument('comment',nargs='?',metavar=metavar('意見'),help=tr('希望這篇怎麼改'))
    rewrite.add_argument('--keep',action='store_true',help=tr('之後每次重寫都套用這則意見；省略時只用在這次'))
    rewrite.add_argument('--allow-redraft',action='store_true',help=tr('允許重新產生大量既有草稿，不再詢問'))
    commands.add_parser('publish',help=tr('把已確認且評分通過的筆記發布到筆記庫')).add_argument('--vault',type=Path,metavar=metavar('路徑'),help=tr('發布到這個筆記庫並記住它；省略時用 setup 設定的筆記庫'))
    describe_commands(commands)
    args=parser.parse_args()
    if not args.command:
        helps = {action.dest: action.help for action in commands._choices_actions}
        home(helps, saved_workspace, next_step(saved_workspace) if saved_workspace else 'setup')
        return
    default = saved_workspace or Path.home()/'.save-post-wiki'
    default_workspace = getattr(args, 'default_workspace', None)
    workspace = default_workspace or args.workspace or default
    if args.command == 'usage':
        if args.days < 1:
            parser.error(tr('--days 必須是正整數'))
        print(workspace_report(workspace.expanduser().resolve(), args.days, args.stage, args.details, args.last_run))
        return
    interactive_setup = args.command == 'setup' and not (default_workspace or args.workspace or args.vault or args.language) and sys.stdin.isatty()
    if interactive_setup:
        # Asked first so that the remaining questions use the answer.
        chosen_language = choose_language(workspace_language(default) or DEFAULT_LANGUAGE)
        set_language(chosen_language)
        print(paint(tr('SavePostWiki 設定'),'title')+paint(tr('  還有兩個問題，之後可以再執行 spw setup 修改'),'dim')+'\n')
        workspace = Path(ask(tr('工作區：收藏、分類和草稿存放的資料夾'), short_path(default))).expanduser()
    enable_progress()
    lib=Library(workspace.expanduser())
    if args.workspace and args.command!='setup':
        print(paint(tr('工作區：{0}', short_path(lib.path)),'dim',sys.stderr),file=sys.stderr)
    with (lib.path/'workspace.lock').open('a') as lock, ExitStack() as scope:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(tr('這個工作區正在被另一個 spw 指令使用，請等它結束後再試。')) from None
        scope.enter_context(workflow(lib, args.command))
        if args.command=='setup':
            # Read before saving: only a workspace that has never been set up is asked about models.
            new_workspace = not (lib.path/'routes.json').exists() \
                and lib.get('vault') is None and lib.get('language') is None
            vault = args.vault
            if interactive_setup:
                current = lib.get('vault')
                answer = ask(tr('Obsidian 筆記庫：發布筆記的資料夾'), short_path(current) if current else None,
                             None if current else tr('先略過，發布時再用 spw publish --vault <路徑> 指定'))
                # Enter returns the current vault as shown, which needs no change.
                vault = Path(answer).expanduser() if answer and answer != short_path(current or '') else None
            language = chosen_language if interactive_setup else args.language or lib.get('language',DEFAULT_LANGUAGE)
            with lib.db:
                if vault:
                    lib.put('vault',str(vault.expanduser().resolve()))
                lib.put('language',language)
            config.parent.mkdir(parents=True,exist_ok=True)
            with NamedTemporaryFile(mode='w',dir=config.parent,delete=False) as handle:
                handle.write(str(lib.path))
            Path(handle.name).replace(config)
            print('\n'+box(tr('設定完成'), [(tr('工作區'), short_path(lib.path)),
                (tr('筆記庫'), short_path(lib.get('vault')) if lib.get('vault') else tr('尚未設定')), (tr('語言'), LANGUAGES[language])]))
            if new_workspace:
                from scripts.models.setup import offer_preset
                if menu.interactive():
                    offer_preset(lib)
                else:
                    print(requirement(lib.routes))
        elif args.command=='models':
            from scripts.models.setup import configure, load_presets
            configure(lib, route_args(args, load_presets()))
        elif args.command=='calibrate':
            require_clis(lib.routes, ['classify'])
            calibrate(lib,args)
        elif args.command=='sync':
            require_clis(lib.routes, list(STAGES))
            sync(lib,args)
        elif args.command=='confirm':
            edits=[v for v in (args.topic,args.intent,args.anchor,args.rule) if v is not None]
            if edits and args.number is None:
                raise ValueError(tr('修改分類時要指定貼文編號，例如：spw confirm 3 --topic 前端設計'))
            if args.restart:
                with lib.db:
                    lib.db.execute("update source set confirmed=0 where coalesce(json_extract(data,'$.training'),0)=0")
                print(tr('所有貼文已改回未確認。'))
            if not any(d for _,d,_ in lib.rows()):
                print(tr('還沒有收藏可以確認，請先執行 spw sync。'))
                return
            if args.number is not None:
                return confirm_post(lib,args)
            preview = lib.get('preview',{})
            if preview and preview.get('fingerprint')==fingerprint(lib):
                print(paint(tr('驗收頁：{0}', short_path(export_preview(lib))),'dim'))
            else:
                warn(tr('分類或語言在草稿產生後有變動：確認完請執行 spw rewrite 更新草稿。'))
            if lib.get('draft_pending'):
                warn(tr('還有意見尚未套用，確認完請執行 spw rewrite。'))
            if sys.stdin.isatty():
                guided_review(lib)
                if preview and preview.get('fingerprint')==fingerprint(lib):
                    export_preview(lib)
        elif args.command=='rewrite':
            if args.keep and not args.comment:
                raise ValueError(tr('--keep 要搭配筆記編號和意見，例如：spw rewrite 2 "引用時寫出作者" --keep'))
            if args.number is not None:
                if not args.comment:
                    raise ValueError(tr('請寫出要怎麼改，例如：spw rewrite {0} "請註明作者"', args.number))
                topic=topic_for(lib,args.number)
                add_feedback(lib,topic,args.comment,args.keep)
                done(tr('已記下對「{topic}」的意見', topic=topic))
            elif lib.get('preview') and menu.interactive() and not collect(lib):
                print(tr('沒有重寫，草稿未變更。'))
                return
            require_clis(lib.routes, list(STAGES))
            with resumable('rewrite'):
                lib.classify()
                make_preview(lib,repair=True,allow_redraft=args.allow_redraft)
            draft_summary(lib, tr('重寫完成'))
            report_incomplete(lib,'rewrite')
        elif args.command=='metrics': metrics(lib,args.switch)
        elif args.command=='publish':
            vault=args.vault or lib.get('vault')
            if not vault: raise ValueError(tr('還不知道要發布到哪個筆記庫。執行 spw publish --vault <筆記庫路徑>，或用 spw setup --vault <筆記庫路徑> 記住它。'))
            publish(lib,Path(vault).expanduser())

def entry():
    """Console entry point for both `spw` and `python3 cli.py`: report errors without a traceback."""
    enable_line_editing()
    try: main()
    except EOFError: sys.exit(tr('這個步驟需要在終端機回答問題。尚未校準也要同步時，可以執行 spw sync --skip-calibrate。'))
    except KeyboardInterrupt: sys.exit(tr('\n已中斷。已完成的部分都已保存，再執行一次同一個指令就會接續。'))
    except (RuntimeError,ValueError,OSError) as exc: sys.exit(str(exc))
    except Exception as exc:
        if os.environ.get('SPW_DEBUG'): raise
        sys.exit(tr('發生未預期的錯誤：{0}: {exc}\n工作區資料已保存。請把這段訊息回報給開發者；要看完整的錯誤追蹤，執行前加上 SPW_DEBUG=1。', type(exc).__name__, exc=exc))

if __name__=='__main__':
    entry()
