import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.models.errors import StageFailure
from scripts.notes.writing import draft_sections
from scripts.storage.library import Library

TEXT = '今天記錄活動。\n沒想到一年後\xa0能站上舞台 AI agent'


def reply(evidence, **changes):
    item = dict(id='a', anchor='a', topic='T', intent='靈感', reason='r', evidence=evidence)
    return ([dict(item, **changes)], {'usage': {}})


class ReplyCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name))
        self.addCleanup(self.lib.db.close)
        self.lib.add([dict(id='a', text=TEXT, example=False, author='w')])
        patcher = patch('scripts.storage.library.generate')
        self.model = patcher.start()
        self.addCleanup(patcher.stop)

    def cached(self):
        return self.lib.db.execute('select count(*) from cache').fetchone()[0]

    def decision(self):
        return self.lib.rows()[0][1]

    def test_whitespace_differences_store_the_source_span(self):
        for quoted in ('記錄活動。沒想到一年後能站上', '記錄活動。 沒想到一年後 能站上', TEXT):
            self.model.return_value = reply(quoted)
            self.lib.db.execute('delete from cache')
            self.lib.db.execute('update source set decision=null')
            self.lib.classify()
            self.assertIn(self.decision()['evidence'], TEXT)
        self.assertEqual(self.decision()['evidence'], TEXT)

    def test_changed_wording_is_rejected_and_not_cached(self):
        for bad in ('記錄活動，沒想到', '', '  \n', None):
            self.model.return_value = reply(bad)
            with self.assertRaisesRegex(StageFailure, '分類失敗（1 則貼文）：模型的回應內容不符要求'):
                self.lib.classify()
            self.assertEqual(self.cached(), 0)
        self.model.return_value = reply('站上舞台')
        self.lib.classify()
        self.assertEqual(self.decision()['evidence'], '站上舞台')

    def test_previously_cached_bad_reply_is_requested_again(self):
        self.model.return_value = reply('站上舞台')
        self.lib.classify()
        self.lib.db.execute('update cache set result=?', ('[]',))
        self.lib.db.execute('update source set decision=null')
        self.lib.classify()
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(self.decision()['evidence'], '站上舞台')

    def test_invalid_writer_reply_is_not_cached(self):
        self.model.return_value = ([{'anchor': 'a'}], {'usage': {}})
        entry = {'source': {'id': 'a'}, 'classification': {'anchor': 'a', 'intent': '學習'}}
        with self.assertRaises(StageFailure) as caught:
            draft_sections(self.lib, {'T': [entry]})
        self.assertEqual(self.cached(), 0)
        saved = Path(str(caught.exception).rsplit('：', 1)[1])
        self.assertTrue(saved.is_file())
