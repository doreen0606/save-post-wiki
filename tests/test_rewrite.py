"""Change requests for spw rewrite and the confirm command that replaced decide."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.notes import rewrite
from scripts.notes.writing import export_preview, fingerprint, make_preview
from scripts.storage.library import Library


def item(id, topic):
    return dict(id=id, anchor=id, topic=topic, intent='學習', reason='r', evidence='text')


GOOD = dict(scores=[35, 25, 20, 15, 5], fatal=False, issue='', evidence='')


class RewriteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.lib = Library(self.path)
        self.addCleanup(self.lib.db.close)
        # Post 1 belongs to the second note, so post and note numbers differ.
        self.lib.add([dict(id=i, text='text', example=False, coverage='full', url='https://example.com/'+i) for i in 'abc'])
        self.lib.classify([item('a', 'Zeta'), item('b', 'Alpha'), item('c', 'Alpha')])

    def run_cli(self, *argv):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['spw', '--workspace', str(self.path), *argv]), \
                contextlib.redirect_stdout(out), patch('sys.stderr', io.StringIO()), \
                patch('sys.stdin.isatty', return_value=False):
            cli.main()
        return out.getvalue()

    def test_note_numbers_follow_the_dashboard_order(self):
        topics = rewrite.note_topics(self.lib)
        self.assertCountEqual(topics, ['Zeta', 'Alpha'])
        self.assertEqual(rewrite.topic_for(self.lib, 2), topics[1])
        with self.assertRaises(ValueError) as caught:
            rewrite.topic_for(self.lib, 3)
        self.assertIn('沒有第 3 篇筆記', str(caught.exception))

    def test_dashboard_numbers_notes_and_posts_separately(self):
        topics = rewrite.note_topics(self.lib)
        with self.lib.db:
            self.lib.put('preview', dict(grades={t: dict(GOOD, topic=t) for t in topics}, fingerprint='f', drafts={},
                                         sections={i: dict(heading='H' + i) for i in 'abc'}))
        page = export_preview(self.lib).read_text()
        self.assertIn('| 筆記編號 | 筆記 | 評分 | 狀態 |', page)
        self.assertIn(f'| 1 | [[{topics[0]}|{topics[0]}]] | 100/100 | 通過 |', page)
        self.assertIn('| 貼文編號 | 用途 | 筆記 | 評分 | 確認 |', page)

    def test_a_post_without_text_updates_the_preview_without_redrafting(self):
        def reply(lib, role, payload, check):
            if role == 'write':
                return [dict(anchor=s['anchor'], heading='H', summary='S', points=['p'], tags=['t'], tools=[],
                             feedback='f') for s in payload['sections']]
            if role == 'synthesize':
                return [dict(overview='O')]
            return [dict(GOOD, topic=payload['topics'][0]['topic'])]
        # Drafts cite the author and date of each post.
        self.lib.add([dict(id=i, text='text', example=False, coverage='full', url='https://example.com/'+i, author='ann',
                           date='2026-01-01') for i in 'abc'])
        self.lib.classify([item('a', 'Zeta'), item('b', 'Alpha'), item('c', 'Alpha')])
        with patch.object(Library, 'infer', autospec=True, side_effect=reply):
            before = make_preview(self.lib)
        self.lib.add([dict(id='empty', text='', example=False, coverage='', url='https://example.com/empty', author='', date='')])
        self.assertNotEqual(fingerprint(self.lib), before['fingerprint'])
        with patch.object(Library, 'infer', side_effect=AssertionError('no model call expected')):
            after = make_preview(self.lib)
        self.assertEqual(after['fingerprint'], fingerprint(self.lib))
        self.assertEqual(after['drafts'], before['drafts'])

    def test_keep_stores_the_comment_for_every_rewrite(self):
        rewrite.add_feedback(self.lib, 'Alpha', 'once')
        rewrite.add_feedback(self.lib, 'Alpha', 'always', keep=True)
        self.assertEqual(self.lib.get('one_time_feedback'), {'Alpha': ['once']})
        self.assertEqual(self.lib.get('writing_feedback'), {'Alpha': ['always']})
        self.assertTrue(self.lib.get('draft_pending'))

    def test_menu_collects_comments_before_rewriting(self):
        topics = rewrite.note_topics(self.lib)
        with self.lib.db:
            self.lib.put('preview', dict(grades={}, fingerprint='f'))
        choices = iter([topics[0], 'keep', rewrite.GO])
        with patch('scripts.notes.rewrite.menu.select', side_effect=lambda *a: next(choices)), \
                patch('scripts.notes.rewrite.ask', return_value='cite authors'):
            self.assertTrue(rewrite.collect(self.lib))
        self.assertEqual(self.lib.get('writing_feedback'), {topics[0]: ['cite authors']})

    def test_leaving_the_menu_stores_nothing(self):
        with patch('scripts.notes.rewrite.menu.select', return_value=rewrite.LEAVE):
            self.assertFalse(rewrite.collect(self.lib))
        self.assertIsNone(self.lib.get('draft_pending'))

    def test_incomplete_arguments_explain_the_full_command(self):
        self.lib.db.close()
        cases = [(('rewrite', '2'), 'spw rewrite 2 "'),
                 (('rewrite', '--keep'), '--keep 要搭配筆記編號和意見'),
                 (('confirm', '--topic', 'X'), '修改分類時要指定貼文編號')]
        for argv, message in cases:
            with self.subTest(argv=argv), self.assertRaises(ValueError) as caught:
                self.run_cli(*argv)
            self.assertIn(message, str(caught.exception))

    def test_removed_commands_are_unknown(self):
        self.lib.db.close()
        for name in ('feedback', 'decide', 'review', 'revise', 'approve'):
            with self.subTest(name=name), self.assertRaises(SystemExit), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.run_cli(name)


if __name__ == '__main__':
    unittest.main()
