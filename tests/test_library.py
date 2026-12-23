import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cli import examples, publish, sync
from scripts.storage.library import Library, clean_name, digest, passed
from scripts.collection.sources import numbered_chain, x_pages
from scripts.notes.writing import export_preview, fingerprint, groups, render

class TrainerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib=Library(Path(self.tmp.name)/'db')
        self.addCleanup(self.lib.db.close)
        self.rows=list(examples(10))
        for i,r in enumerate(self.rows):
            if i<9: r['example']=False
        self.lib.add(self.rows)
        self.ds=[dict(id=r['id'],intent='學習',topic='提示詞' if i in (1,2) else '主題'+str(i),reason='各自的取用目的',
                      evidence=r['text'][:5],anchor=r['id']) for i,r in enumerate(self.rows)]
        self.lib.classify(self.ds)

    def store_preview(self):
        topics=groups(self.lib)
        sec={d['id']:dict(heading='案例'+d['id'],summary='摘要',points=['觀點'],next='建議',tags=['方法']) for d in self.ds}
        g={t:dict(scores=[35,25,20,15,5],fatal=False,issue='通過',evidence='來源') for t in topics}
        docs={t:render(t,entries,sec) for t,entries in topics.items()}
        with self.lib.db: self.lib.put('preview',dict(grades=g,sections=sec,drafts=docs,fingerprint=fingerprint(self.lib)))

    def test_confirm_then_publish_and_resist_overwrite(self):
        vault=Path(self.tmp.name)/'vault'; self.store_preview()
        with self.assertRaises(ValueError): publish(self.lib,vault)
        for r in self.rows:self.lib.decide(r['id'])
        publish(self.lib,vault); publish(self.lib,vault)
        notes=list((vault/'收藏知識庫').glob('*.md'))
        self.assertFalse(any('主題9' in p.name for p in notes))
        note=next(p for p in notes if '提示詞' in p.name)
        self.assertEqual(note.read_text().count('## 案例'),2)
        note.write_text('人工編輯')
        with self.assertRaises(ValueError): publish(self.lib,vault)
        self.assertEqual(note.read_text(),'人工編輯')

    def test_feedback_scope_resume_isolation(self):
        for r in self.rows:self.lib.decide(r['id'])
        self.lib.decide('example:1',topic='提示詞',rule='優先收創意')
        states=[c for s,d,c in self.lib.rows()]
        self.assertEqual(states[:4],[1,0,0,1])
        other=Library(Path(self.tmp.name)/'other')
        self.assertEqual(other.get('rules',[]),[]); other.db.close()
        same=Library(self.lib.path)
        self.assertEqual(same.get('rules'),['優先收創意']); same.db.close()
        self.assertEqual(self.lib.add(self.rows),[])

    def test_gate_and_interrupted_sync(self):
        args=SimpleNamespace(platform='threads',account='p',full=False)
        args.skip_calibrate=False
        args.csv=None
        with patch('builtins.input',return_value='c'), patch('cli.calibrate') as trainer:
            sync(self.lib,args)
            trainer.assert_called_once()
        args.skip_calibrate=True
        with self.lib.db:self.lib.put('active',True); self.lib.put('checkpoint:threads:p',['old'])
        def failed():
            yield [dict(self.rows[0],id='new')],None
            raise RuntimeError('disconnect')
        with patch('cli.pages',return_value=failed()),self.assertRaises(RuntimeError):sync(self.lib,args)
        self.assertEqual(self.lib.get('checkpoint:threads:p'),['old'])
        self.assertTrue(any(s['id']=='new' for s,d,c in self.lib.rows()))

    def test_revision_and_unread_source(self):
        r=dict(self.rows[0],text='新內容')
        self.assertTrue(self.lib.add([r]))
        self.assertTrue(self.lib.add([self.rows[0]]))
        self.assertEqual(self.lib.rows()[0][0],self.rows[0])
        self.assertFalse(passed(dict(scores=[31,20,20,15,10],fatal=False)))
        self.assertFalse(passed(dict(scores=[35,25,20,15,5],fatal=True)))

    def test_x_pagination(self):
        responses=iter([dict(data=[dict(id='1',author_id='2',text='x')],meta={'next_token':'abc'}),dict(data=[],meta={})])
        urls=[]
        def fetch(u):urls.append(u);return next(responses)
        pages=list(x_pages('fake','42',fetch));self.assertEqual(pages[-1][1],'complete')
        self.assertIn('pagination_token=abc',urls[-1])

    def test_thread_chain_excludes_replies(self):
        def card(i,a,text): return dict(native=str(i),author=a,text=text)
        root=card(1,'a','start\n1 / 2')
        self.assertEqual(len(numbered_chain(root,[root,card(7,'b','test'),card(2,'a','finish\n2 / 2')])),2)
        self.assertEqual(numbered_chain(root,[card(99,'a','unrelated\n1 / 2')]),[])

    def test_first_full_and_incremental_stop(self):
        args=SimpleNamespace(platform='threads',account='local',full=False,csv=None,skip_calibrate=True,allow_redraft=False)
        with self.lib.db: self.lib.put('active',True)
        first=self.rows[:2]
        new=dict(self.rows[2],id='new-post')
        def second():
            yield [new]+first,None
            self.fail('A matching old head should stop the incremental scan')
        with patch.object(self.lib,'classify'), patch('cli.make_preview'), patch('cli.export_preview'), patch('cli.pages',return_value=iter([(first,'visible-bottom')])):
            sync(self.lib,args)
        with patch.object(self.lib,'classify'), patch('cli.make_preview'), patch('cli.export_preview'), patch('cli.pages',return_value=second()):
            sync(self.lib,args)
        self.assertEqual(self.lib.get('checkpoint:threads:local'),['new-post','example:1','example:2'])

    def test_failed_topics_wait_while_the_others_publish(self):
        self.store_preview()
        for r in self.rows:self.lib.decide(r['id'])
        p=self.lib.get('preview')
        failed=next(t for t in p['grades'] if t in groups(self.lib,examples=False))
        p['grades'][failed]['fatal']=True
        with self.lib.db:self.lib.put('preview',p)
        out=io.StringIO()
        with contextlib.redirect_stdout(out): publish(self.lib,self.tmp.name)
        names={n.name for n in (Path(self.tmp.name)/'收藏知識庫').glob('*.md')}
        self.assertNotIn(clean_name(failed)+'.md',names)
        self.assertTrue(names)
        self.assertIn(f'未發布：{failed}（評分未通過，執行 spw rewrite 重寫）',out.getvalue())

    def test_a_published_note_stays_while_its_new_draft_fails(self):
        self.store_preview()
        for r in self.rows:self.lib.decide(r['id'])
        with contextlib.redirect_stdout(io.StringIO()): publish(self.lib,self.tmp.name)
        p=self.lib.get('preview')
        failed=next(t for t in p['grades'] if t in groups(self.lib,examples=False))
        p['grades'][failed]['fatal']=True
        with self.lib.db:self.lib.put('preview',p)
        with contextlib.redirect_stdout(io.StringIO()): publish(self.lib,self.tmp.name)
        note=Path(self.tmp.name)/'收藏知識庫'/(clean_name(failed)+'.md')
        self.assertTrue(note.is_file())
        self.assertIn(clean_name(failed)+'.md',self.lib.get('published:'+str(note.parent.resolve())))

    def test_a_topic_with_unconfirmed_posts_waits(self):
        self.store_preview()
        topics=groups(self.lib,examples=False)
        waiting=next(iter(topics))
        for d in self.ds:
            if d['topic']!=waiting: self.lib.decide(d['id'])
        out=io.StringIO()
        with contextlib.redirect_stdout(out): publish(self.lib,self.tmp.name)
        self.assertIn(f'未發布：{waiting}（還有',out.getvalue())

    def test_pending_feedback_or_stale_drafts_block_approval(self):
        self.store_preview()
        for r in self.rows:self.lib.decide(r['id'])
        with self.lib.db:self.lib.put('draft_pending',True)
        with self.assertRaises(ValueError) as caught: publish(self.lib,self.tmp.name)
        self.assertIn('spw rewrite',str(caught.exception))
