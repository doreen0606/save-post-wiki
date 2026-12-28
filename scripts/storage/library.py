import hashlib
import json
import re
import sqlite3
import time
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path

from scripts.i18n import tr
from scripts.progress import done, heading, progress
from scripts.models.telemetry import register
from scripts.models.runs import prompt_metadata
from scripts.notes.intents import INTENTS
from scripts.models.providers import ROOT, RULES, generate, stage_instructions
from scripts.models.presets import load_routes
from scripts.models.errors import StageFailure, stage_failure
from scripts.models.usage import STAGES

def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)

def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()

# Leaves room for ".md" and conflict suffixes within the 255-byte file name limit.
NAME_BYTES = 240


def clean_name(title):
    """The note's file name without extension: the title with characters Obsidian or the file system reject removed."""
    name = re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|#^\[\]\x00-\x1f]', ' ', title)).strip(' .')
    if not name:
        raise ValueError(tr('筆記標題不能是空白，或只有檔名不允許的符號。請換一個標題。'))
    return name.encode()[:NAME_BYTES].decode(errors='ignore').rstrip(' .')


def topic_key(title):
    """Titles with the same key share a file, so they are the same topic."""
    return clean_name(title).casefold()


def same_topic(title, known):
    """Return the known title that shares this title's file name, or the title itself."""
    return next((k for k in known if topic_key(k) == topic_key(title)), title)

def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(content, encoding='utf8')
    tmp.replace(path)

def source_span(quote, text):
    """Return the passage of text that matches quote apart from whitespace, or None."""
    chars = ''.join(quote.split()) if isinstance(quote, str) else ''
    if not chars:
        return None
    if quote in text:
        return quote
    match = re.search(r'\s*'.join(map(re.escape, chars)), text)
    return match.group() if match else None


def check_classification(items, pending, decided):
    """Validate a classifier reply and return items whose evidence is verbatim source text."""
    sources = {s['id']: s for s in pending}
    if len(items) != len(pending) or {i['id'] for i in items} != set(sources):
        raise ValueError('Classification must cover exactly the pending sources.')
    # A title that would share a note file with an existing or earlier title joins that topic.
    known = [d['topic'] for d in decided.values()]
    canonical = []
    for item in items:
        topic = same_topic(item['topic'], known)
        known.append(topic)
        canonical.append(dict(item, topic=topic))
    items = canonical
    assignments = dict(decided, **{i['id']: i for i in items})
    checked = []
    for item in items:
        evidence = source_span(item['evidence'], sources[item['id']]['text'])
        if item['intent'] not in INTENTS or evidence is None:
            raise ValueError('Invalid classification evidence for ' + item['id'])
        anchor = assignments.get(item['anchor'])
        if not anchor or anchor['topic'] != item['topic'] or anchor['anchor'] != item['anchor']:
            raise ValueError('Invalid section anchor')
        checked.append(dict(item, evidence=evidence))
    return checked


class Library:
    def __init__(self, path):
        self.trace = {}
        self.path = Path(path).resolve()
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.path/'library.sqlite')
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS source(id TEXT PRIMARY KEY, data TEXT, decision TEXT, initial TEXT, confirmed INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS revision(id TEXT, hash TEXT, data TEXT, PRIMARY KEY(id,hash));
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,role TEXT,model TEXT,result TEXT,elapsed REAL);
        CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY, kind TEXT, data TEXT);
        """)
        self.db.execute("PRAGMA busy_timeout=30000")
        self.routes = load_routes(self.path/'routes.json')

    def get(self,k,default=None):
        r=self.db.execute('select value from settings where key=?',(k,)).fetchone()
        return json.loads(r[0]) if r else default

    def put(self,k,v):
        self.db.execute('insert or replace into settings values (?,?)',(k,encode(v)))

    def audit(self,k,v):
        self.db.execute('insert into audit(kind,data) values (?,?)',(k,encode(v)))

    def add(self,rows):
        changed=[]
        with self.db:
            for r in rows:
                current=self.db.execute('select data from source where id=?',(r['id'],)).fetchone()
                if current and json.loads(current[0])==r:
                    continue
                self.db.execute('insert or ignore into revision values (?,?,?)',(r['id'],digest(r),encode(r)))
                if current and not self.db.execute("select 1 from audit where kind='decision' and json_extract(data,'$.after.id')=? and json_extract(data,'$.before')!=json_extract(data,'$.after')",(r['id'],)).fetchone():
                    self.db.execute('update source set decision=null where id=?',(r['id'],))
                self.db.execute('insert into source(id,data) values (?,?) on conflict(id) do update set data=excluded.data,confirmed=0',(r['id'],encode(r)))
                if not current and not r.get('training'):
                    sample = self.db.execute('select decision from source where id=? and confirmed=1',
                                             ('training:'+r['id'],)).fetchone()
                    if sample and sample[0]:
                        decision = json.loads(sample[0])
                        if decision['anchor']==decision['id'] and decision['evidence'] in r['text']:
                            decision.update(id=r['id'], anchor=r['id'])
                            self.db.execute('update source set initial=?, decision=? where id=?',
                                            (encode(decision),encode(decision),r['id']))
                changed.append(r['id'])
        return changed

    def rows(self, training=False):
        query = """select data,decision,confirmed from source
                   where coalesce(json_extract(data,'$.training'),0)=? order by rowid"""
        return [(json.loads(s),json.loads(d) if d else None,c)
                for s,d,c in self.db.execute(query,(training,))]

    def has_preferences(self):
        return bool(self.get('rules',[]) or self.db.execute(
            'select 1 from source where confirmed=1 and decision is not null limit 1'
        ).fetchone())

    def infer(self,role,payload,check=None):
        """Cache only replies that pass check(items); a fault that often passes is tried again once."""
        try:
            return self.request(role,payload,check)
        except StageFailure as exc:
            if not exc.passing: raise
            progress.info('%s', tr('{0}（{1}）沒有得到可用的回應，自動重試一次', STAGES.get(role,role), self.subject(role,payload)))
        return self.request(role,payload,check)

    def request(self,role,payload,check=None):
        """Return a cached reply that still passes check(items), or send the request."""
        payload = dict(payload, output_language=self.get('language','zh-TW'))
        instructions = stage_instructions(role, payload)
        key=digest([role,self.routes[role],instructions,payload])
        meta = dict(self.trace, **prompt_metadata(RULES[role], instructions, payload))
        start=time.monotonic()
        row=self.db.execute('select result from cache where key=?',(key,)).fetchone()
        if row:
            try:
                if check: check(json.loads(row[0]))
            except (ValueError,KeyError,TypeError,AttributeError):
                with self.db: self.db.execute('delete from cache where key=?',(key,))
            else:
                with self.db: register(self,key,role,payload,meta,True)
                return json.loads(row[0])
        try:
            items,receipt=generate(role,payload,self.routes,instructions)
        except Exception as exc:
            with self.db: register(self,key,role,payload,dict(meta, **getattr(exc, 'receipt', {}), elapsed=time.monotonic()-start, status='failed'),False)
            saved=self.save_reply(role,getattr(exc,'raw',None))
            raise stage_failure(role,self.routes[role],self.subject(role,payload),str(exc),saved) from exc
        with self.db:
            register(self,key,role,payload,dict(meta, **receipt, elapsed=time.monotonic()-start),False)
        result=encode(items)
        if check:
            try: check(json.loads(result))
            except (ValueError,KeyError,TypeError,AttributeError) as exc:
                saved=self.save_reply(role,result)
                raise stage_failure(role,self.routes[role],self.subject(role,payload),f'Invalid stage output: {exc}',saved) from exc
        with self.db:
            self.db.execute('insert or replace into cache values (?,?,?,?,?)',(key,role,encode(self.routes[role]),result,time.monotonic()-start))
        return items

    def subject(self,role,payload):
        """What a failed request was about, in the reader's terms."""
        if role=='classify': return tr('{0} 則貼文', len(payload.get('sources',[])))
        topic=self.trace.get('topic')
        return tr('主題「{topic}」', topic=topic) if topic else STAGES.get(role,role)

    def save_reply(self,role,raw):
        """Keep a reply that failed, so the reason can be checked later; return its path."""
        if not raw: return None
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        path=self.path/'model-errors'/f'{stamp}-{role}-{uuid4().hex[:6]}.txt'
        atomic(path,raw if isinstance(raw,str) else encode(raw))
        return path

    def classify(self, incoming=None, example_filter=None, training=False):
        rows=self.rows(training=training)
        pending=[s for s,d,_ in rows if not d and s['text'] and (example_filter is None or s['example']==example_filter)]
        if incoming is None and len({s['example'] for s in pending})>1:
            self.classify(example_filter=False, training=training)
            self.classify(example_filter=True, training=training)
            return
        if not pending: return
        heading(tr('分類 · {0} 則貼文', len(pending)))
        # Every section, once: a shortlist could leave out the right topic and cause a duplicate note.
        existing=list({d['anchor']:{'topic':d['topic'],'anchor':d['anchor'],'intent':d['intent']}
                       for s,d,_ in rows if d and s['example']==pending[0]['example']}.values())
        confirmed = self.db.execute('select data,decision from source where confirmed=1 and decision is not null order by rowid desc limit 20').fetchall()
        examples = []
        for raw, assignment in reversed(confirmed):
            source, decision = json.loads(raw), json.loads(assignment)
            examples.append(dict(excerpt=source['text'][:240], intent=decision['intent'], topic=decision['topic']))
        payload={'sources':pending,'existing':existing,'preferences':self.get('rules',[]),
                 'confirmed_examples':examples}
        baseline=[]
        if self.get('measure_baseline',False) and self.has_preferences() and not training and incoming is None:
            baseline=self.infer('classify',dict(payload,preferences=[],confirmed_examples=[]))
        decided={d['id']:d for _,d,_ in rows if d}
        check=lambda reply: check_classification(reply,pending,decided)
        items=check(incoming if incoming is not None else self.infer('classify',payload,check))
        with self.db:
            if baseline: self.audit('baseline',baseline)
            for item in items:
                self.db.execute('update source set decision=?,initial=coalesce(initial,?) where id=?',(encode(item),encode(item),item['id']))
        done(tr('{0} 則貼文分進 {1} 個主題', len(items), len({i['topic'] for i in items})))

    def decide(self,id,topic=None,intent=None,anchor=None,rule=None,training=False):
        rows=self.rows(training=training)
        src,old,_=next(row for row in rows if row[0]['id']==id)
        d=dict(old)
        if topic:
            topic=same_topic(topic,[o['topic'] for s,o,_ in rows if o and s['id']!=id])
        for k,v in [('topic',topic),('intent',intent),('anchor',anchor)]:
            if v: d[k]=v
        if topic and topic!=old['topic'] and not anchor: d['anchor']=id
        if d['anchor']!=id and not any(other and other['id']==other['anchor']==d['anchor'] and other['topic']==d['topic'] and other['intent']==d['intent'] and s['example']==src['example'] for s,other,_ in rows):
            raise ValueError(tr('只能併入同一個筆記標題、同一種用途的段落。請改選段落，或先把標題和用途改成一致。'))
        with self.db:
            if d!=old:
                d['reason']='使用者指定歸類；原始判定保留於對照紀錄。'
                for s,other,_ in rows:
                    if other and other['topic'] in {old['topic'],d['topic']}:
                        if s['id']!=id and other['anchor']==id and (d['anchor']!=id or d['topic']!=old['topic']):
                            other['anchor']=s['id']
                        self.db.execute('update source set confirmed=0,decision=? where id=?',(encode(other),s['id']))
            self.db.execute('update source set decision=?, confirmed=1 where id=?',(encode(d),id))
            if rule: self.put('rules',self.get('rules',[])+[rule])
            self.audit('decision',{'before':old,'after':d,'rule':rule})

# Pass thresholds, kept out of evals/rubric.md so the grader cannot aim at them: total, fidelity (score 1) and technical coverage (score 2).
PASS_TOTAL, PASS_FIDELITY, PASS_COVERAGE = 85, 32, 20

def passed(g):
    scores=g['scores']
    return (len(scores)==5 and all(type(x) is int and 0<=x<=m for x,m in zip(scores,[35,25,20,15,5]))
            and scores[0]>=PASS_FIDELITY and scores[1]>=PASS_COVERAGE and sum(scores)>=PASS_TOTAL and g.get('fatal') is False)

def failed_checks(g):
    """The pass rules a grade misses, in the reader's words."""
    scores=g['scores']; reasons=[]
    if g.get('fatal'): reasons.append(tr('有嚴重錯誤：捏造證據、作者歸屬錯誤，或把提案寫成已驗證的做法'))
    if sum(scores)<PASS_TOTAL: reasons.append(tr('總分 {0}，需要 {PASS_TOTAL}', sum(scores), PASS_TOTAL=PASS_TOTAL))
    if scores[0]<PASS_FIDELITY: reasons.append(tr('忠實度 {0}/35，需要 {PASS_FIDELITY}', scores[0], PASS_FIDELITY=PASS_FIDELITY))
    if scores[1]<PASS_COVERAGE: reasons.append(tr('技術涵蓋 {0}/25，需要 {PASS_COVERAGE}', scores[1], PASS_COVERAGE=PASS_COVERAGE))
    return reasons
