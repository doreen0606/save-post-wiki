import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cli
from scripts.models import menu
from scripts.notes import review
from scripts.storage.library import Library
from scripts.ui import width

RAW = 'ann\n2d\n主文第一行\n1\n/\n2\nTranslate\n105K\n476\n\nann\n續文內容\nReply to ann...\nhttps://www.threads.com/@ann/post/p2'


def source(n, **extra):
    return dict(dict(id=f's{n}', author='ann', text=f'貼文{n}', url=f'https://example.org/{n}', example=False), **extra)


def decision(n, **extra):
    return dict(dict(id=f's{n}', anchor=f's{n}', topic='標題A', intent='學習', reason='理由', evidence=f'貼文{n}'), **extra)


class DisplayTests(unittest.TestCase):
    def test_parts_separate_saved_post_and_replies(self):
        parts = review.split_parts(dict(author='ann', text=RAW))
        self.assertEqual(parts[0], ('', 'ann\n主文第一行\n（1/2）'))
        self.assertEqual(parts[1], ('https://www.threads.com/@ann/post/p2', 'ann\n續文內容'))

    def test_decision_box_lines_have_equal_display_width(self):
        shown = review.render(source(1, text=RAW), decision(1, reason='很長的理由' * 30), 0, 50, color=False)
        box = shown[shown.index('┌'):].splitlines()
        self.assertEqual({width(line) for line in box}, {50})
        for label in ('收藏的貼文', '同作者回覆 1', 'AI 判定', '筆記標題', '用途'):
            self.assertIn(label, shown)

    def test_long_menu_scrolls(self):
        frames = []
        options = [(i, f'項目{i}') for i in range(50)]
        keys = iter([b'j'] * 30 + [b'\r'])
        with patch.object(menu.shutil, 'get_terminal_size', return_value=SimpleNamespace(columns=80, lines=10)):
            self.assertEqual(menu.choose('t', options, lambda: next(keys), frames.append), 30)
        self.assertLessEqual(max(f.count('\n') for f in frames), 8)


class ReviewFlowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name))
        self.addCleanup(self.lib.db.close)
        self.lib.add([source(1), source(2)])
        self.lib.classify([decision(1), decision(2)])

    def run_review(self, answers, typed=()):
        with patch.object(menu, 'select', side_effect=answers), \
                patch('builtins.input', side_effect=list(typed)), patch('builtins.print'):
            review.browse(self.lib)
        return {s['id']: (d, c) for s, d, c in self.lib.rows()}

    def test_confirm_from_list(self):
        rows = self.run_review(['s2', 'ok', review.DONE])
        self.assertEqual((rows['s1'][1], rows['s2'][1]), (0, 1))

    def test_confirm_every_unconfirmed_post_of_a_topic_at_once(self):
        with patch.object(menu, 'select', side_effect=['s1', 'topic', review.DONE]) as select, \
                patch('builtins.print'):
            review.browse(self.lib)
        self.assertIn(('topic', '確認「標題A」全部 2 則未確認的貼文'), select.call_args_list[1].args[1])
        rows = {s['id']: c for s, _, c in self.lib.rows()}
        self.assertEqual(rows, {'s1': 1, 's2': 1})

    def test_a_topic_with_one_unconfirmed_post_offers_no_bulk_action(self):
        self.run_review(['s1', 'ok', review.DONE])
        with patch.object(menu, 'select', side_effect=['s2', 'back', review.DONE]) as select, \
                patch('builtins.print'):
            review.browse(self.lib)
        self.assertNotIn('topic', [key for key, _ in select.call_args_list[1].args[1]])

    def test_edit_title_intent_and_rule(self):
        rows = self.run_review(['s1', 'edit', 'topic', review.CUSTOM, 'intent', '靈感',
                                'rule', 'save', review.DONE], typed=['新標題', '我的規則'])
        d, confirmed = rows['s1']
        self.assertEqual((d['topic'], d['intent'], d['anchor'], confirmed), ('新標題', '靈感', 's1', 1))
        self.assertEqual(self.lib.get('rules'), ['我的規則'])

    def test_merge_into_another_section_without_typing_ids(self):
        rows = self.run_review(['s2', 'edit', 'anchor', 's1', 'save', review.DONE])
        self.assertEqual(rows['s2'][0]['anchor'], 's1')

    def test_cancel_changes_nothing(self):
        rows = self.run_review(['s1', 'edit', 'intent', '靈感', 'cancel', None])
        self.assertEqual((rows['s1'][0]['intent'], rows['s1'][1]), ('學習', 0))


class LimitTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name))
        self.addCleanup(self.lib.db.close)

    def run_sync(self, limit):
        args = SimpleNamespace(platform='threads', account='p', full=False, skip_calibrate=True, allow_redraft=False, csv=None, limit=limit)
        batch = [dict(source(n), id=f'threads:p:{n}', text=f'內容{n}') for n in range(5)]
        with patch.object(cli, 'pages', return_value=iter([(batch, 'visible-bottom')])), \
                patch.object(self.lib, 'classify'), patch('builtins.print'):
            cli.sync(self.lib, args)
        return [s['id'][-1] for s, _, _ in self.lib.rows()]

    def test_limit_takes_the_next_new_posts_and_keeps_checkpoint(self):
        self.assertEqual(self.run_sync(2), ['0', '1'])
        self.assertIsNone(self.lib.get('checkpoint:threads:p'))
        self.assertEqual(self.run_sync(2), ['0', '1', '2', '3'])
        self.assertEqual(self.run_sync(None), ['0', '1', '2', '3', '4'])
        self.assertTrue(self.lib.get('checkpoint:threads:p'))


class ThreadScanTests(unittest.TestCase):
    def test_stops_at_first_other_author_and_keeps_pinned(self):
        from scripts.collection.thread_detail import conversation
        def card(native, author, text='x'):
            return dict(native=native, author=author, text=text)
        root = card('r', 'ann')
        cards = [card('above', 'ann'), root, card('pin', 'bob', '已置頂\nhi'), card('a', 'ann'),
                 card('b', 'bob'), card('late', 'ann'), card('p2', 'ann', 'Pinned\nmore')]
        found, ended = conversation(root, cards)
        self.assertEqual([c['native'] for c in found], ['above', 'r', 'a', 'p2'])
        self.assertTrue(ended)

    def test_keeps_parts_of_a_numbered_thread_after_another_author(self):
        from scripts.collection.thread_detail import conversation
        def card(native, author, text):
            return dict(native=native, author=author, text=text)
        root = card('1', 'ann', 'first\n1 / 3')
        cards = [root, card('2', 'ann', 'second\n2 / 3'), card('b', 'bob', 'hi'), card('chat', 'ann', 'reply to bob'),
                 card('other', 'ann', 'score\n3 / 4'), card('3', 'ann', 'third\n3 / 3')]
        found, ended = conversation(root, cards)
        self.assertEqual([c['native'] for c in found], ['1', '2', '3'])
        self.assertTrue(ended)
