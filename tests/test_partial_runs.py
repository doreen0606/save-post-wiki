"""One topic's failure leaves the others finished, and a passing fault is tried again once."""
import contextlib
import io
import subprocess
import sys
import unittest
from collections import Counter
from unittest.mock import patch

import cli
from scripts.models.errors import StageFailure
from scripts.models.providers import ProviderFailure
from scripts.notes.rewrite import add_feedback
from scripts.notes.writing import export_preview
from tests.drafting import DraftingTestCase

UNREADABLE = 'Provider returned an unreadable response.'
SIGN_IN = 'Sign in to the provider CLI and retry.'


class PartialRunTests(DraftingTestCase):
    topics = ('Alpha', 'Beta', 'Gamma')

    def setUp(self) -> None:
        super().setUp()
        self.calls: Counter = Counter()

    def failing(self, role: str, topic: str, message: str = UNREADABLE, times: int = 99):
        """A model that fails for one stage and topic the given number of times."""
        def model(name, payload, *rest):
            subject = {'write': lambda: payload['sections'][0]['topic'], 'synthesize': lambda: payload['topic'],
                       'grade': lambda: payload['topics'][0]['topic']}[name]()
            self.calls[name, subject] += 1
            if (name, subject) == (role, topic) and self.calls[name, subject] <= times:
                raise ProviderFailure(message, {})
            return self.reply(name, payload)
        return model

    def test_other_topics_finish_when_one_fails(self) -> None:
        for role in ('write', 'synthesize', 'grade'):
            with self.subTest(role=role):
                with self.lib.db:
                    self.lib.db.execute("delete from settings where key='preview'")
                    self.lib.db.execute('delete from cache')
                self.calls.clear()
                after = self.draft(self.failing(role, 'Beta'))
                self.assertEqual(set(after['drafts']), {'Alpha', 'Gamma'})
                self.assertEqual(set(after['incomplete']), {'Beta'})
                ready, waiting = cli.publishable(self.lib, list(self.topics), after['grades'])
                self.assertEqual(ready, ['Alpha', 'Gamma'])
                self.assertIn('spw rewrite', waiting['Beta'])
                self.assertIn('尚無草稿', export_preview(self.lib).read_text())
                self.assertEqual(cli.next_step(self.lib.path), 'rewrite')

    def test_the_next_run_drafts_only_the_topic_that_failed(self) -> None:
        self.draft(self.failing('synthesize', 'Beta'))
        after = self.draft()
        self.assertEqual({p['topic'] for role, p in self.requests if role == 'synthesize'}, {'Beta'})
        self.assertEqual(after['incomplete'], {})
        self.assertEqual(set(after['drafts']), set(self.topics))

    def test_a_failure_keeps_the_earlier_draft_and_the_pending_comment(self) -> None:
        first = self.draft()
        add_feedback(self.lib, 'Beta', 'Shorter')
        after = self.draft(self.failing('write', 'Beta'), repair=True)
        self.assertEqual(after['drafts'], first['drafts'])
        self.assertNotIn('Beta', cli.publishable(self.lib, list(self.topics), after['grades'])[0])
        self.draft(repair=True)
        self.assertEqual(self.sent('write')['feedback']['reader'], ['Shorter'])

    def test_a_passing_fault_is_tried_again_once(self) -> None:
        after = self.draft(self.failing('write', 'Beta', times=1))
        self.assertEqual(after['incomplete'], {})
        self.assertEqual(self.calls['write', 'Beta'], 2)

    def test_a_second_fault_is_not_tried_again(self) -> None:
        self.draft(self.failing('write', 'Beta'))
        self.assertEqual(self.calls['write', 'Beta'], 2)

    def test_a_problem_that_affects_every_topic_stops_the_run(self) -> None:
        def signed_out(role, payload, *_):
            self.calls[role] += 1
            raise ProviderFailure(SIGN_IN, {})
        after = self.draft(signed_out)
        self.assertLessEqual(self.calls['write'], 2)
        self.assertEqual(self.calls['synthesize'], 0)
        self.assertEqual(set(after['incomplete']), set(self.topics))

    def test_a_timeout_is_not_tried_again(self) -> None:
        def slow(role, payload, *_):
            self.calls[role] += 1
            raise subprocess.TimeoutExpired('claude', 420)
        self.draft(slow)
        self.assertEqual(self.calls['write'], len(self.topics))

    def test_the_command_saves_finished_notes_then_reports_the_failure(self) -> None:
        out = io.StringIO()
        argv = ['spw', '--workspace', str(self.lib.path), 'rewrite']
        with patch.object(sys, 'argv', argv), patch('cli.require_clis'), contextlib.redirect_stdout(out), \
                patch('scripts.storage.library.generate', side_effect=self.failing('grade', 'Beta')), \
                patch('sys.stdin.isatty', return_value=False), patch('sys.stderr', io.StringIO()), \
                self.assertRaises(StageFailure) as caught:
            cli.main()
        self.assertIn('2 篇通過評分，1 篇未完成（Beta）', out.getvalue())
        self.assertIn('評分失敗（主題「Beta」）', str(caught.exception))
        self.assertEqual(str(caught.exception).count('處理後再執行 spw rewrite'), 1)
        self.assertEqual(set(self.lib.get('preview')['drafts']), {'Alpha', 'Gamma'})


if __name__ == '__main__':
    unittest.main()
