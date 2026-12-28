from scripts.i18n import listing, tr
from scripts.progress import done, heading, progress, warn
from scripts.ui import live, pad, paint, short_path, width, wrap
from scripts.notes.evidence import attach, check_quotes, missing_quotes, quote_lines, trusted_grade
from scripts.notes.note_tags import normalize_tag
from scripts.models.usage import STAGES, evidence_report
from collections import defaultdict
from threading import Event
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor, as_completed
import shutil
import sys
from scripts.models.errors import StageFailure
from scripts.models.providers import stage_instructions
from scripts.storage.library import Library, atomic, clean_name, digest, encode, failed_checks, passed, topic_key


def groups(lib, examples=True):
    by_topic=defaultdict(list)
    for src,d,_ in lib.rows():
        if d and (examples or not src['example']):
            by_topic[d['topic']].append({'source':attach(src),'classification':d})
    names=defaultdict(list)
    for topic in by_topic: names[topic_key(topic)].append(topic)
    clashes=[ts for ts in names.values() if len(ts)>1]
    if clashes:
        raise ValueError(tr('這些標題會寫進同一個檔案，請用 spw confirm 改成同一個標題：')+tr('；').join(listing(ts) for ts in clashes))
    return by_topic


def draft_sections(lib, topics, feedback=None, previous=None):
    """Write every section of the given topics in one request; each section carries its intent.

    `previous` holds the sections that the feedback is about.
    """
    inputs=[]
    for topic, entries in topics.items():
        by_anchor=defaultdict(list)
        for entry in entries: by_anchor[entry['classification']['anchor']].append(entry)
        inputs.extend({'topic':topic,'anchor':anchor,'materials':parts} for anchor,parts in by_anchor.items())
    if not inputs: return {}
    check=lambda items: validate_sections(items, {i['anchor'] for i in inputs})
    payload={'sections':inputs,'feedback':feedback or {}}
    if previous: payload['previous']=previous
    return check(lib.infer('write',payload,check))


def validate_sections(items, expected):
    if len(items)!=len(expected) or {i['anchor'] for i in items}!=expected:
        raise ValueError('Writer did not return each section exactly once')
    for i in items:
        checks=i.get('feedback')
        if isinstance(checks,list) and all(isinstance(v,str) for v in checks):
            i['feedback']='\n'.join('- '+v for v in checks)
        if not isinstance(i.get('tools'),list) or not all(isinstance(v,str) for v in i['tools']):
            raise ValueError('Tools must be a list of names.')
        if not all(isinstance(i.get(k),str) and i[k].strip() for k in ['heading','summary','feedback']) or not all(isinstance(i.get(k),list) and i[k] and all(isinstance(v,str) for v in i[k]) for k in ['points','tags']):
            raise ValueError('Invalid writer output')
    return {i['anchor']:i for i in items}


SCORE_MAXIMA = (35, 25, 20, 15, 5)


def check_synthesis(items):
    """One item with a nonempty Markdown overview and, when present, a string display title."""
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        raise ValueError('Synthesis must return exactly one item.')
    item = items[0]
    if not isinstance(item.get('overview'), str) or not item['overview'].strip():
        raise ValueError('Synthesis overview must be nonempty text.')
    if item.get('display_title') is not None and not isinstance(item['display_title'], str):
        raise ValueError('Synthesis display_title must be text.')
    return items


def check_grade(items, topic):
    """One item for this topic with five in-range integer scores, a boolean fatal flag, an issue and a list of quotes."""
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        raise ValueError('Grader must return exactly one item.')
    grade = items[0]
    if grade.get('topic') != topic:
        raise ValueError('Unexpected grade topic')
    scores = grade.get('scores')
    if not (isinstance(scores, list) and len(scores) == len(SCORE_MAXIMA)
            and all(type(x) is int and 0 <= x <= top for x, top in zip(scores, SCORE_MAXIMA))):
        raise ValueError('Grade scores must be five integers within the rubric maxima.')
    if type(grade.get('fatal')) is not bool or not isinstance(grade.get('issue'), str):
        raise ValueError('Grade needs fatal and issue.')
    evidence = grade.get('evidence')
    if not isinstance(evidence, list) or not all(
            isinstance(item, dict) and all(isinstance(item.get(key), str) for key in ('source', 'quote')) for item in evidence):
        raise ValueError('Grade evidence must be a list of source and quote pairs.')
    return items


# English for the values stored with each post.
SOURCE_LABELS = {
    '學習':'Learning', '靈感':'Inspiration', '工具':'Tool', '資源':'Resource', '校準示例':'Calibration example',
    '手動匯入':'Manual import', '收藏頁可見文字':'Visible bookmark text',
    '使用者提供的文字':'User-provided text', '待補原文':'Original text pending',
    '書籤 API 貼文':'Bookmarks API post', '公開合成示例':'Synthetic example',
    '已讀原文頁可見同作者回覆；完整度未確認':'Visible author replies; completeness unconfirmed',
    '部分擷取，續文讀取失敗':'Partial capture; continuation unavailable',
}


def coverage_label(coverage, language):
    """How much of a post was captured, in the note language."""
    if language != 'en':
        return coverage
    return SOURCE_LABELS.get(coverage, coverage).replace('已讀編號串文 ', 'Numbered installments captured: ')


def render(topic,entries,sections,overview=None,language='zh-TW'):
    en = language == 'en'

    by_anchor=defaultdict(list)
    for e in entries: by_anchor[e['classification']['anchor']].append(e)
    tags=sorted({norm for a in by_anchor for tag in sections[a]['tags'] if (norm:=normalize_tag(tag))})
    intents=sorted({e['classification']['intent'] for e in entries})
    media=sorted({{'threads':'Threads','x':'X','linkedin':'LinkedIn','example':'校準示例'}.get(e['source']['id'].split(':')[0], '手動匯入') for e in entries})
    tools=sorted({v for a in by_anchor for v in sections[a].get('tools',[]) if isinstance(v,str) and v.strip()})
    if en:
        intents = [SOURCE_LABELS.get(i,i) for i in intents]
        media = [SOURCE_LABELS.get(m,m) for m in media]
    exclude={normalize_tag(v).casefold() for v in intents+media+tools}
    tags=[v for v in tags if v.casefold() not in exclude]
    out=['---','intent: '+encode(intents),'media: '+encode(media),'tool: '+encode(tools),'tags: '+encode(tags),'---','# '+topic,'']
    if overview:
        out+=['## Summary and recommendation' if en else '## 摘要與最佳建議','',overview,'']
    if len(by_anchor)>1:
        out+=['**Contents**' if en else '**本篇目錄**','']
        out += ['- [[#'+sections[a]['heading']+']]' for a in by_anchor]+['']
    for a,parts in by_anchor.items():
        d=parts[0]['classification']; w=sections[a]; creative=d['intent']=='靈感'
        section_label = ('Design details' if creative else 'Key takeaways') if en else ('值得留意的細節' if creative else '重點學習')
        out+=['## '+w['heading'],'',*( [w['summary'],''] if overview!=w['summary'] else [] ),'**'+section_label+'**','']
        out+=['- '+p for p in w['points']]
        out+=['','**AI feedback**' if en else '**AI 反饋**','',w.get('feedback') or w.get('next',''),'']
        for e in parts:
            s=e['source']
            coverage = coverage_label(s['coverage'], language)
            author = s['author'] or ('Original post' if en else '原文')
            prefix = 'Source: ' if en else '來源：'
            out += [f"{prefix}[{author}]({s['url']}) · {coverage} · {s['date']}"]
        out+=['','^s-'+digest(a)[:12],'']

    return '\n'.join(out)


# Topics drafted at the same time; each runs writer, synthesis and grading in order.
DRAFT_WORKERS = 2
# Failed-grade reasons sit under the topic name.
REASON_INDENT = ' ' * 6
# Rewriting more existing drafts than this asks first: a model or instruction change redrafts every topic.
REDRAFT_CONFIRM_THRESHOLD = 5
# Each topic needs at least one writer, one synthesis and one grading request.
REQUESTS_PER_TOPIC = 3


def confirm_redraft(count, allow, command):
    """Ask before regenerating many existing drafts; without a terminal require --allow-redraft."""
    if count <= REDRAFT_CONFIRM_THRESHOLD or allow:
        return
    message = tr('{count} 個已有草稿的主題需要重新產生與評分（至少 {0} 次模型請求）。', count * REQUESTS_PER_TOPIC, count=count)
    if not sys.stdin.isatty():
        raise ValueError(message + tr('確認後請執行：spw {command} --allow-redraft', command=command))
    if input(message + tr('繼續？[y/N]：')).strip().lower() not in ('y', 'yes'):
        raise ValueError(tr('已取消，草稿未變更。'))


def make_preview(lib, repair=False, allow_redraft=False, command='rewrite'):
    """Draft changed topics; with repair (rewrite), also rewrite failed topics with their grade as feedback."""
    topics=groups(lib)
    if not topics: raise ValueError(tr('還沒有已分類的貼文，請先執行 spw sync。'))
    prior=lib.get('preview',{})
    feedback={t:g for t,g in prior.get('grades',{}).items() if not passed(g)} if repair else {}
    # Rewrites that a reader asked for but that failed grading, while the version that passed stayed in place.
    held={t:h for t,h in prior.get('held',{}).items() if t in topics}
    if repair: feedback.update({t:h['grade'] for t,h in held.items()})
    versions={r:[lib.routes[r],stage_instructions(r)] for r in ('write','synthesize','grade')}
    user_feedback=lib.get('writing_feedback',{})
    temporary=lib.get('one_time_feedback',{})
    language=lib.get('language','zh-TW')
    signatures={t:digest([es,versions,language,user_feedback.get(t,[])]) for t,es in topics.items()}
    # Two grades of a topic are comparable while its posts, the language and the grader stay the same.
    comparable={t:digest([es,language,versions['grade']]) for t,es in topics.items()}
    selected={t:es for t,es in topics.items() if t in feedback or temporary.get(t,[])!=prior.get('applied_feedback',{}).get(t,[]) or signatures[t]!=prior.get('signatures',{}).get(t)}
    requested = feedback.keys() | {t for t in selected if temporary.get(t, [])}
    redrafts = [t for t in selected if t in prior.get('drafts', {}) and t not in requested]
    confirm_redraft(len(redrafts), allow_redraft, command)
    with lib.db:
        for topic in topics.keys() - selected.keys():
            lib.audit('preview_reuse', dict(lib.trace, topic=topic, version=prior.get('versions', {}).get(topic)))
    if not selected and prior.get('fingerprint')==fingerprint(lib):
        progress.info(tr('✓ 草稿已是最新版本'))
        if prior.get('incomplete'):
            # An earlier failure that this run does not retry must not be reported again.
            prior=dict(prior,incomplete={})
            with lib.db: lib.put('preview',prior)
        return prior
    sections=dict(prior.get('sections',{}))
    grades={t:g for t,g in prior.get('grades',{}).items() if t in topics}
    titles=dict(prior.get('titles',{}))
    abstracts=dict(prior.get('abstracts',{}))
    drafts={t:v for t,v in prior.get('drafts',{}).items() if t in topics}
    draft_versions = {t:v for t,v in prior.get('versions',{}).items() if t in topics}
    def trigger(topic):
        if topic not in prior.get('drafts', {}):
            return 'initial draft'
        if topic in feedback:
            return 'failed-grade revision'
        if (temporary.get(topic, []) != prior.get('applied_feedback', {}).get(topic, [])
                or digest(user_feedback.get(topic, [])) != prior.get('feedback_digests', {}).get(topic, digest([]))):
            return 'reader feedback'
        return 'material or configuration change'
    traces={t:dict(lib.trace, topic=t, version=uuid4().hex, trigger=trigger(t)) for t in selected}
    with lib.db:
        for topic in selected: lib.audit('draft_start', traces[topic])
    topic_width = max(map(width, selected), default=0)

    # Topics that did not finish, with the reason; empty for those a blocking failure left unstarted.
    incomplete={}
    blocked=Event()

    def stage(role, work, report, note=''):
        """Run one stage for every topic still going, DRAFT_WORKERS at a time, reporting each as it finishes."""
        active=[t for t in selected if t not in incomplete]
        if blocked.is_set(): incomplete.update(dict.fromkeys(active,''))
        if not active or blocked.is_set(): return {}
        heading(tr('{0} · {1} 個主題{note}', STAGES[role], len(active), note=note))
        def task(topic):
            if blocked.is_set(): return None
            child=Library(lib.path)
            child.trace=traces[topic]
            try: return work(child, topic)
            except StageFailure as exc:
                # Set here, before this worker takes the next topic.
                if exc.blocking: blocked.set()
                raise
            finally: child.db.close()
        results={}
        with ThreadPoolExecutor(max_workers=DRAFT_WORKERS) as pool:
            running={pool.submit(task, topic): topic for topic in active}
            for number, future in enumerate(as_completed(running), 1):
                topic=running[future]
                counter=f'[{number:>{len(str(len(active)))}}/{len(active)}]'
                line=f'{counter} {pad(topic, topic_width)}'
                try:
                    result=future.result()
                except StageFailure as exc:
                    incomplete[topic]=str(exc)
                    warn(tr('{line}  失敗，其他主題會繼續', line=line) if not exc.blocking else tr('{line}  失敗，停止產生其餘草稿', line=line))
                    continue
                if result is None:
                    incomplete[topic]=''
                    continue
                results[topic]=result
                report(line, topic, result)
        return results

    # Only these rewrites correct an existing version; changed posts or settings start afresh.
    revising={t for t in selected if traces[t]['trigger'] in ('failed-grade revision','reader feedback')}
    def note_feedback(topic):
        return {'reader':user_feedback.get(topic,[])+temporary.get(topic,[]),'grader':trusted_grade(feedback.get(topic))}
    def write(child, topic):
        anchors=dict.fromkeys(e['classification']['anchor'] for e in selected[topic]) if topic in revising else ()
        assessed=held[topic]['sections'] if topic in held else prior.get('sections',{})
        previous=[assessed[a] for a in anchors if a in assessed]
        return draft_sections(child,{topic:selected[topic]},note_feedback(topic),previous)
    def synthesize(child, topic):
        payload={'topic':topic,'sections':written[topic]}
        comments=note_feedback(topic)
        if comments['reader'] or comments['grader']: payload['feedback']=comments
        if topic in revising and topic in held:
            payload['previous']={k:held[topic][k] for k in ('overview','display_title')}
        elif topic in revising and topic in prior['abstracts']:
            payload['previous']={'overview':prior['abstracts'][topic],'display_title':prior['titles'].get(topic,topic)}
        item,=child.infer('synthesize',payload,check_synthesis)
        return item
    def grade(child, topic):
        result,=child.infer('grade',{'topics':[{'topic':topic,'materials':selected[topic],'draft':new_drafts[topic]}]},
                            lambda items: check_grade(items, topic))
        result=check_quotes(result,selected[topic],new_drafts[topic])
        with child.db:
            child.audit('draft_grade', dict(child.trace, draft_digest=digest(new_drafts[topic]),
                        scores=result['scores'], passed=passed(result)))
        return result

    def report_missing(count):
        progress.info('%s%s', REASON_INDENT, tr('評分引用了 {count} 段找不到的文字，先到驗收頁核對，再決定是否採信', count=count))

    def report_grade(line, topic, result):
        score=tr('{line}  {0} 分', sum(result["scores"]), line=line)
        missing=missing_quotes(result)
        if passed(result):
            done(score)
            if missing: report_missing(missing)
            return
        warn(score + tr('，未通過'))
        for reason in failed_checks(result):
            progress.info('%s%s', REASON_INDENT, reason)
        if result.get('issue'):
            columns = shutil.get_terminal_size().columns - len(REASON_INDENT) - 1
            for part in wrap(tr('模型說明：') + result['issue'], max(20, columns)):
                progress.info('%s%s', REASON_INDENT, paint(part, 'dim', live.stream))
        if missing: report_missing(missing)

    written=stage('write', write, lambda line, t, w: done(tr('{line}  {0} 段', len(w), line=line)), tr('，一次處理 {DRAFT_WORKERS} 個', DRAFT_WORKERS=DRAFT_WORKERS))
    overviews=stage('synthesize', synthesize, lambda line, t, item: done(
        (line + (tr('  標題：{0}', item["display_title"]) if item.get('display_title') not in (None, '', t) else '')).rstrip()))
    new_drafts={}
    overviews={t:item for t,item in overviews.items() if t not in incomplete}
    new_titles={t:item.get('display_title') or t for t,item in overviews.items()}
    for topic in overviews:
        materials=selected[topic]
        new_drafts[topic]=render(new_titles[topic],materials,written[topic],overviews[topic]['overview'],language)
    graded=stage('grade', grade, report_grade)
    def keeps_passing_version(topic):
        return (not passed(graded[topic]) and topic in grades and passed(grades[topic])
                and prior.get('comparable',{}).get(topic)==comparable[topic])
    for topic in graded:
        if topic in incomplete: continue
        if keeps_passing_version(topic):
            rejected=lib.path/'rejected-drafts'/(clean_name(topic)+'.md')
            atomic(rejected,new_drafts[topic])
            warn(tr('「{topic}」的新版未通過評分，保留原本 {0} 分的版本；新版存到：{1}', sum(grades[topic]['scores']), short_path(rejected), topic=topic))
            if topic in held or traces[topic]['trigger']=='reader feedback':
                held[topic]={'grade':graded[topic],'sections':written[topic],'overview':overviews[topic]['overview'],'display_title':new_titles[topic]}
            continue
        held.pop(topic,None)
        titles[topic]=new_titles[topic]
        abstracts[topic]=overviews[topic]['overview']
        draft_versions[topic]=traces[topic]['version']
        sections.update(written[topic])
        drafts[topic]=new_drafts[topic]
        grades[topic]=graded[topic]
    if set(grades)|set(incomplete)!=set(topics): raise ValueError(tr('評分結果和主題對不上，請再執行一次 spw rewrite。'))
    # An unfinished topic keeps its earlier records, so the next run selects it again.
    def unless_incomplete(new, key):
        old=prior.get(key,{})
        return {**{t:v for t,v in new.items() if t not in incomplete}, **{t:old[t] for t in incomplete if t in old}}
    signatures=unless_incomplete(signatures,'signatures')
    comparable=unless_incomplete(comparable,'comparable')
    applied=unless_incomplete(temporary,'applied_feedback')
    feedback_digests=unless_incomplete({t:digest(v) for t,v in user_feedback.items()},'feedback_digests')
    preview={'incomplete':incomplete,'held':held,'comparable':comparable,'versions':draft_versions,'feedback_digests':feedback_digests,'titles':titles,'applied_feedback':applied,'abstracts':abstracts,'signatures':signatures,'grades':grades,'sections':sections,'fingerprint':fingerprint(lib),'drafts':drafts}
    with lib.db:
        lib.put('preview',preview)
        lib.put('draft_pending',False)
    export_preview(lib)
    return preview

def fingerprint(lib):
    rows = [(s,d) for s,d,_ in lib.rows()]
    language = lib.get('language','zh-TW')
    return digest(rows if language == 'zh-TW' else [language, rows])

def export_preview(lib):
    p=lib.get('preview')
    folder=lib.path/'review'
    out=[tr('# 收藏分類與筆記驗收'),'','[['+tr('模型用量')+']]','',tr('逐則核對原文、用途與筆記標題，用 spw confirm 確認分類，用 spw rewrite 修改筆記，最後執行 spw publish 發布。'),'',
         tr('## 筆記'),'',tr('| 筆記編號 | 筆記 | 評分 | 狀態 |'),'|---|---|---:|---|']
    # Numbered like the spw rewrite menu: groups() order, collection posts only.
    for number,topic in enumerate(groups(lib,examples=False),1):
        g=p['grades'].get(topic)
        if g: out.append(f"| {number} | [[{clean_name(topic)}|{topic}]] | {sum(g['scores'])}/100 | {tr('通過') if passed(g) else tr('未通過')} |")
    out+=['',tr('## 貼文'),'',tr('| 貼文編號 | 用途 | 筆記 | 評分 | 確認 |'),'|---|---|---|---:|---|']
    details=[]
    for n,(s,d,c) in enumerate(lib.rows(),1):
        if not d: continue
        t=d['topic']; name=clean_name(t); g=p['grades'].get(t); section=p['sections'].get(d['anchor'])
        link=f"[[{name}#{section['heading']}|{t}・{section['heading']}]]" if g and section else t+tr('（{0}）', tr('尚無草稿'))
        score=f"{sum(g['scores'])}/100" if g else '—'
        out.append(f"| {n} | {tr(d['intent'])} | {link} | {score} | {tr('已確認') if c else tr('待確認')} |")
        original=lib.db.execute('select initial from source where id=?',(s['id'],)).fetchone()[0]
        import json
        original=json.loads(original)
        details += [tr('## {n}．{t}', n=n, t=t),'',tr('貼文 ID：`')+s['id']+'`','',tr('初判：')+tr(original['intent'])+tr('／')+original['topic'],'',tr('目前判定：')+tr(d['intent'])+tr('／')+d['topic'],'',tr(d['reason']),'',tr('引用原文：')+d['evidence'],'',
                    tr('原文（{0}）：', coverage_label(s['coverage'], lib.get('language','zh-TW'))),'',*['> '+l for l in s['text'].splitlines()],'',
                    *([tr('評分（忠實／技術細節／AI 查核／整合歸類／清晰度）：')+listing(map(str,g['scores'])),'',tr('評分意見：')+g['issue'],'',tr('評分依據：'),'',*quote_lines(g),''] if g else []),
                    tr('[原文連結](')+s['url']+')','']
    files={clean_name(t)+'.md':v for t,v in p['drafts'].items()}
    files[f"Evidence/{tr('模型用量')}.md"]=evidence_report(lib.db)
    files[f"Evidence/{tr('開始驗收')}.md"]='\n'.join(out+['']+details)
    previous=lib.get('review_files',{})
    for name,h in previous.items():
        stale=folder/name
        if name not in files and stale.is_file() and digest(stale.read_text())==h:
            archive=lib.path/'review-history'/h/name
            archive.parent.mkdir(parents=True,exist_ok=True)
            stale.replace(archive)
    for name,data in files.items(): atomic(folder/name,data)
    with lib.db: lib.put('review_files',{k:digest(v) for k,v in files.items()})
    return folder/'Evidence'/(tr('開始驗收')+'.md')

