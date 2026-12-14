#!/usr/bin/env python3
"""Local saved-post onboarding and incremental collection."""
import argparse
from contextlib import closing
import fcntl
from itertools import islice
import json
import os
from pathlib import Path
import sys

from scripts.progress import enable_progress, progress
from scripts.storage.library import Library, ROOT, atomic, clean_name, digest, passed
from scripts.collection.sources import read_csv, threads_pages, x_pages
from scripts.notes.writing import export_preview, fingerprint, groups, indexes, make_preview, render

def examples(n):
    for i,(_,raw) in enumerate(json.loads((ROOT/'examples.json').read_text())[:n],1):
        yield {'id':f'example:{i}','text':raw,'author':'校準示例','url':'#example-'+str(i),'coverage':'公開合成示例','date':'','example':True}

def onboard(lib,args):
    if not lib.rows():
        progress.info("→ 準備首批校準來源（最多十筆）")
        if args.csv:
            rows=list(islice(read_csv(args.csv,args.platform,args.account),10))
        elif args.platform in ('threads','x') and args.connect:
            rows=[]
            with closing(pages(lib,args)) as iterator:
                for batch,end in iterator:
                    rows.extend(batch[:10-len(rows)])
                    if len(rows)==10 or end: break
        else:
            rows=[]
        uniq={s['id']:s for s in rows if s['text']}
        lib.add([*uniq.values(),*examples(10-len(uniq))])
        progress.info("✓ 已保存首批：%d 筆收藏、%d 筆示例", len(uniq), 10-len(uniq))
    lib.classify()
    p=make_preview(lib)
    print('逐筆審閱：',export_preview(lib))
    print('每筆使用 decide 編號，確認完後使用 approve --vault 路徑。')
    if sys.stdin.isatty(): guided_review(lib)

def guided_review(lib):
    print('完整試稿：',export_preview(lib))
    while True:
        pending=[(n,s,d) for n,(s,d,c) in enumerate(lib.rows(),1) if d and not c]
        if not pending: break
        n,s,d=pending[0]
        print(f"\n第 {n} 筆　{d['intent']}／{d['topic']}\n{s['text']}\n\n歸類理由：{d['reason']}")
        answer=input('? 等待人工審閱：Enter 確認，e 修改，q 儲存離開：').strip().lower()
        if answer=='q': return
        if answer=='e':
            target=input('主題（Enter 沿用）：').strip()
            intent=input('用途〔學習／靈感〕（Enter 沿用）：').strip()
            if intent and intent not in ('學習','靈感'): continue
            ix=input('索引（Enter 沿用）：').strip()
            anchor=input('若要共用段落，輸入目標來源 ID（Enter 略過）：').strip()
            rule=input('只在你希望推廣成個人偏好時輸入規則：').strip()
            lib.decide(s['id'],target,intent,ix,anchor,rule)
        elif not answer: lib.decide(s['id'])
    make_preview(lib)
    print('十筆分類確認完成，請閱讀整批預覽：',export_preview(lib))
    if input('輸入「核准」發布，或 Enter 保留草稿：').strip()=='核准':
        vault=input('Obsidian vault 路徑：').strip()
        if vault: approve(lib,Path(vault).expanduser())

def pages(lib,args):
    if args.platform=='threads':
        known=set() if args.full or not lib.get('checkpoint:threads:'+args.account) else {s['id'] for s,_,_ in lib.rows() if not s.get('retry_detail')}
        return threads_pages(lib.path/('browser-'+digest(args.account)[:16]),args.account,known)
    if args.platform=='x':
        token=os.environ.get('X_USER_TOKEN')
        if not token or args.account=='local': raise ValueError('Set X_USER_TOKEN and supply the X user ID via --account.')
        return x_pages(token,args.account)
    if not args.csv: raise ValueError('LinkedIn requires --csv with url, author, date, text columns.')
    return iter([(list(read_csv(args.csv,'linkedin',args.account)),'complete')])

def sync(lib,args):
    if not lib.get('active') or lib.get('calibrating'):
        print('此工作區須完成首次校準或核准目前的校準版本。')
        return onboard(lib,args)
    key='checkpoint:'+args.platform+':'+args.account
    previous=lib.get(key,[])
    known={s['id'] for s,_,_ in lib.rows()}
    partial={s['id'] for s,_,_ in lib.rows() if s.get('retry_detail') and s['id'].startswith(f'{args.platform}:{args.account}:')}
    encountered=[]; seen=set(); old_count=0; state=None; added=0
    progress.info("→ 同步 %s 收藏", args.platform)
    iterator=pages(lib,args)
    try:
        for batch,end in iterator:
            for s in batch:
                if s['id'] in seen: continue
                seen.add(s['id']); encountered.append(s['id'])
                old_count=old_count+1 if s['id'] in known else 0
                if s['id'] not in known or not previous or args.full or args.platform=='linkedin' or s['id'] in partial:
                    added+=len(lib.add([s]))
            if batch:
                progress.info("→ 已掃描 %d 筆，新增或更新 %d 筆", len(seen), added)
            if end: state=end; break
            if not args.full and previous and set(previous)<=seen and partial<=seen and old_count>=len(previous):
                state='checkpoint'; break
    finally:
        if hasattr(iterator,'close'): iterator.close()
    if not state: raise ValueError('Incomplete scan; prior successful checkpoint retained.')
    with lib.db:
        lib.put(key,encountered[:10])
        lib.audit('sync',{'source':key,'seen':len(seen),'changed':added,'state':state})
    print(f'掃描 {len(seen)} 筆，新增或更新 {added} 筆，狀態 {state}')
    missing=[s['id'] for s,_,_ in lib.rows() if not s['text']]
    if missing: print('待補原文：',', '.join(missing))
    lib.classify()
    make_preview(lib)
    print('更新預覽：',export_preview(lib))

def approve(lib,vault):
    p=lib.get('preview',{})
    rows=lib.rows()
    if lib.get('draft_pending') or len(rows)<10 or not all(c for s,d,c in rows if s['text']) or fingerprint(lib)!=p.get('fingerprint'):
        raise ValueError('先逐筆確認並更新預覽，再核准整批。')
    if not all(passed(g) for g in p['grades'].values()):
        raise ValueError('仍有未通過評分的主題，請先修稿。')
    topics=groups(lib,examples=False)
    files={clean_name(t)+'.md':render(t,es,p['sections'],p.get('abstracts',{}).get(t)) for t,es in topics.items()}

    dest=Path(vault).resolve()/'收藏知識庫'
    saved=lib.get('published:'+str(dest),{})
    conflicts=[]
    for name,value in files.items():
        path=dest/name
        if path.exists() and path.read_text()!=value and digest(path.read_text())!=saved.get(name):
            atomic(lib.path/'conflicts'/name,value)
            conflicts.append(name)
    if conflicts: raise ValueError('人工編輯衝突，新稿已放入 conflicts：'+', '.join(conflicts))
    for name,prior_hash in saved.items():
        path=dest/name
        if name not in files and path.is_file() and digest(path.read_text())==prior_hash:
            archived=lib.path/'publication-history'/prior_hash/name
            archived.parent.mkdir(parents=True,exist_ok=True)
            archived.write_text(path.read_text())
            path.unlink()
    for name,value in files.items(): atomic(dest/name,value)
    with lib.db:
        lib.put('published:'+str(dest),{k:digest(v) for k,v in files.items()})
        lib.put('vault',str(vault))
        lib.put('active',True); lib.put('calibrating',False)
        lib.audit('approved',{'fingerprint':p['fingerprint'],'rules':lib.get('rules',[]),'destination':str(dest)})
    print('核准完成：',dest)

def metrics(lib):
    records={d['id']:d for (data,) in lib.db.execute("select data from audit where kind='baseline' order by seq") for d in json.loads(data)}
    totals={'預設用途吻合':0,'個人化用途吻合':0,'預設位置吻合':0,'個人化位置吻合':0}
    reviewed=0
    for src,current,c in lib.rows():
        if not c or src['id'] not in records: continue
        before=records[src['id']]
        initial=json.loads(lib.db.execute('select initial from source where id=?',(src['id'],)).fetchone()[0])
        for label,pred in [('預設',before),('個人化',initial)]:
            totals[label+'用途吻合']+=int(current['intent']==pred['intent'])
            totals[label+'位置吻合']+=int(current['topic']==pred['topic'])
        reviewed+=1
    print(json.dumps(dict(已驗收新樣本=reviewed,**totals),ensure_ascii=False,indent=2))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workspace',type=Path,default=Path.home()/'.save-post-wiki')
    commands=parser.add_subparsers(dest='command')
    for cmd in ['onboard','sync']:
        p=commands.add_parser(cmd)
        p.add_argument('--csv',type=Path)
        p.add_argument('--platform',choices=['threads','x','linkedin'],default='threads')
        p.add_argument('--account',default='local')
        p.add_argument('--connect',action='store_true'); p.add_argument('--full',action='store_true')
    p=commands.add_parser('feedback'); p.add_argument('number',type=int); p.add_argument('comment')
    p=commands.add_parser('decide'); p.add_argument('number',type=int); p.add_argument('--topic')
    p.add_argument('--intent',choices=['學習','靈感']); p.add_argument('--index'); p.add_argument('--anchor'); p.add_argument('--rule')
    for name in ['calibrate','review','repair','metrics','usage']: commands.add_parser(name)
    commands.add_parser('approve').add_argument('--vault',required=True,type=Path)
    args=parser.parse_args()
    if not args.command:
        args.command='onboard'; args.csv=None; args.platform='threads'; args.account='local'; args.full=False; args.connect=False
        if sys.stdin.isatty():
            answer=input('首次校準：輸入收藏 CSV 路徑，或按 Enter 使用十筆公開示例：').strip()
            if answer: args.csv=Path(answer).expanduser()
    enable_progress()
    lib=Library(args.workspace)
    with (lib.path/'workspace.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.command=='onboard': onboard(lib,args)
        elif args.command=='sync': sync(lib,args)
        elif args.command=='decide':
            rows=lib.rows()
            if not 1<=args.number<=len(rows): raise ValueError('Invalid row number')
            lib.decide(rows[args.number-1][0]['id'],args.topic,args.intent,args.index,args.anchor,args.rule)
            if lib.get('preview',{}).get('fingerprint')==fingerprint(lib): export_preview(lib)
            else: print('分類已更新。完成修改後使用 review 重新產生預覽。')
        elif args.command=='calibrate':
            with lib.db:
                lib.db.execute('update source set confirmed=0'); lib.put('calibrating',True)
            print('已開啟重新校準，使用 review 查看素材。')
        elif args.command in ('review','repair'):
            lib.classify()
            make_preview(lib,args.command=='repair')
            print('預覽已就緒，請開啟驗收頁審閱：', export_preview(lib))
        elif args.command=='feedback':
            rows=lib.rows()
            if not 1<=args.number<=len(rows): raise ValueError('Invalid row number')
            topic=rows[args.number-1][1]['topic']
            feedback=lib.get('writing_feedback',{})
            feedback.setdefault(topic,[]).append(args.comment)
            with lib.db:
                lib.put('writing_feedback',feedback)
                lib.put('draft_pending',True)
                lib.audit('writing_feedback',{'topic':topic,'comment':args.comment})
            print('已記錄寫作回饋，使用 review 重新出稿。')
        elif args.command=='usage':
            from scripts.models.telemetry import report
            print(report(lib))
        elif args.command=='metrics': metrics(lib)
        elif args.command=='approve': approve(lib,args.vault)

if __name__=='__main__':
    try: main()
    except (RuntimeError,ValueError,OSError) as exc: sys.exit(str(exc))
