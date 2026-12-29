"""A rewrite that fails grading does not replace a version that passed."""
import json
import unittest

import cli
from scripts.notes.rewrite import add_feedback
from tests.drafting import FAIL, PASS, DraftingTestCase


class KeptVersionTests(DraftingTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.first = self.draft()

    def comment_and_fail(self) -> dict:
        add_feedback(self.lib, 'Alpha', 'Shorter')
        self.scores['Alpha'] = FAIL
        return self.draft(repair=True)

    def test_a_failed_rewrite_keeps_the_version_that_passed(self) -> None:
        after = self.comment_and_fail()
        for key in ('drafts', 'grades', 'sections', 'abstracts', 'titles', 'versions'):
            with self.subTest(key=key):
                self.assertEqual(after[key], self.first[key])
        self.assertIn('overview 2', (self.lib.path / 'rejected-drafts' / 'Alpha.md').read_text())

    def test_the_comment_waits_for_the_next_rewrite_which_corrects_the_rejected_version(self) -> None:
        self.comment_and_fail()
        ready, waiting = cli.publishable(self.lib, ['Alpha'], self.first['grades'])
        self.assertEqual(ready, [])
        self.assertIn('spw rewrite', waiting['Alpha'])
        self.assertEqual(cli.next_step(self.lib.path), 'rewrite')
        self.scores['Alpha'] = PASS
        after = self.draft(repair=True)
        self.assertEqual(self.sent('synthesize')['previous']['overview'], 'overview 2')
        self.assertEqual(self.sent('write')['previous'][0]['summary'], 'summary 2')
        self.assertEqual(self.sent('write')['feedback']['reader'], ['Shorter'])
        self.assertEqual(self.sent('write')['feedback']['grader']['issue'], self.issue)
        self.assertEqual(after['held'], {})
        self.assertIn('overview 3', after['drafts']['Alpha'])
        self.assertEqual(cli.publishable(self.lib, ['Alpha'], after['grades'])[0], ['Alpha'])

    def test_changed_posts_replace_the_old_version_even_when_the_new_one_fails(self) -> None:
        self.lib.add([self.post('Alpha', 'Alpha, extended')])
        self.classify()
        self.scores['Alpha'] = FAIL
        self.assertIn('overview 2', self.draft(repair=True)['drafts']['Alpha'])

    def test_a_new_writer_model_does_not_replace_a_passing_note_or_block_publishing(self) -> None:
        self.lib.routes = dict(self.lib.routes, write=['claude', 'other-model', 'medium'])
        (self.lib.path / 'routes.json').write_text(json.dumps(self.lib.routes))
        self.scores['Alpha'] = FAIL
        after = self.draft(repair=True)
        self.assertEqual(after['drafts'], self.first['drafts'])
        self.assertEqual(cli.publishable(self.lib, ['Alpha'], after['grades'])[0], ['Alpha'])
        self.draft(repair=True)
        self.assertEqual(self.requests, [])

    def test_a_new_grader_is_not_compared_with_the_old_grade(self) -> None:
        self.lib.routes = dict(self.lib.routes, grade=['claude', 'other-model', 'medium'])
        (self.lib.path / 'routes.json').write_text(json.dumps(self.lib.routes))
        self.scores['Alpha'] = FAIL
        self.assertEqual(self.draft(repair=True)['grades']['Alpha']['scores'], FAIL)


if __name__ == '__main__':
    unittest.main()
