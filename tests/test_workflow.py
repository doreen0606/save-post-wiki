"""Exercise the real local pipeline with deterministic provider responses."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cli import approve, examples
from scripts.notes.writing import export_preview, make_preview
from scripts.storage.library import Library, digest

class WorkflowTest(unittest.TestCase):
    def test_train_render_review_migrate_and_publish(self):
        with tempfile.TemporaryDirectory() as folder:
            lib=Library(Path(folder)/'workspace')
            self.addCleanup(lib.db.close)
            posts=list(examples(10))
            posts[0]['example']=False
            posts[0]['id']='threads:me:demo'
            lib.add(posts)
            def fake(role,payload,routes,instructions=None):
                if role=='classify':
                    items=[dict(id=s['id'],anchor=s['id'],topic='操作方法'+s['id'].split(':')[0],index='流程',
                                intent='學習',reason='方法',evidence=s['text'][:5]) for s in payload['sources']]
                elif role=='learn':
                    items=[dict(anchor=s['anchor'],heading='方法'+str(n),summary='來源摘要',points=['原文重點'],
                                feedback=['缺少量測。'],tags=['工具','Obsidian','學習'],tools=['Obsidian']) for n,s in enumerate(payload['sections'])]
                elif role=='synthesize': items=[dict(topic=payload['topic'],overview='先建立可驗證條件。')]
                else: items=[dict(topic=e['topic'],scores=[35,25,20,15,5],fatal=False,issue='可回溯',evidence='原文') for e in payload['topics']]
                return items,dict(usage={},request_id='test',reported_model=None)
            with patch('scripts.storage.library.generate',side_effect=fake):
                lib.classify()
                p=make_preview(lib)
            note=p['drafts']['操作方法threads']
            self.assertIn('intent: ["學習"]',note)
            self.assertIn('media: ["Threads"]',note)
            self.assertIn('tool: ["Obsidian"]',note)
            self.assertIn('tags: ["工具"]',note)
            self.assertIn('## 摘要與最佳建議\n\n先建立',note)
            path=export_preview(lib)
            self.assertEqual(path.parent.name,'Evidence')
            root=path.parent.parent
            old=root/'模型用量.md';old.write_text('previous report')
            with lib.db:lib.put('review_files',dict(lib.get('review_files'),**{old.name:digest(old.read_text())}))
            export_preview(lib)
            self.assertFalse(old.exists())
            self.assertTrue((path.parent/'模型用量.md').exists())
            for s in posts:lib.decide(s['id'])
            vault=Path(folder)/'vault'
            approve(lib,vault)
            published=list((vault/'收藏知識庫').glob('*.md'))
            self.assertEqual(len(published),1)
            self.assertNotIn('模型用量',published[0].read_text())
