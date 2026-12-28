"""A rewrite tells both writing stages what was wrong and shows them the version being corrected."""
import unittest

from scripts.notes.rewrite import add_feedback
from tests.drafting import FAIL, PASS, DraftingTestCase


class RevisionFeedbackTests(DraftingTestCase):
    def test_a_first_draft_sends_no_feedback_or_previous_version(self) -> None:
        self.draft()
        self.assertEqual(set(self.sent('synthesize')), {'topic', 'sections', 'output_language'})
        self.assertNotIn('previous', self.sent('write'))

    def test_a_failed_grade_reaches_the_writer_and_the_synthesis(self) -> None:
        self.scores['Alpha'] = FAIL
        self.draft()
        self.scores['Alpha'] = PASS
        self.draft(repair=True)
        for role in ('write', 'synthesize'):
            with self.subTest(role=role):
                self.assertEqual(self.sent(role)['feedback']['grader']['issue'], self.issue)
        self.assertEqual(self.sent('write')['previous'][0]['summary'], 'summary 1')
        self.assertEqual(self.sent('synthesize')['previous'], {'overview': 'overview 1', 'display_title': 'Alpha'})

    def test_a_reader_comment_reaches_the_synthesis(self) -> None:
        self.draft()
        add_feedback(self.lib, 'Alpha', 'Name the author first')
        self.draft(repair=True)
        self.assertEqual(self.sent('synthesize')['feedback'], {'reader': ['Name the author first'], 'grader': None})
        self.assertEqual(self.sent('synthesize')['previous']['overview'], 'overview 1')

    def test_changed_posts_are_written_afresh_with_kept_comments(self) -> None:
        self.draft()
        add_feedback(self.lib, 'Alpha', 'Always name the author', keep=True)
        self.draft(repair=True)
        self.lib.add([self.post('Alpha', 'Alpha, extended')])
        self.classify()
        self.draft(repair=True)
        self.assertNotIn('previous', self.sent('synthesize'))
        self.assertEqual(self.sent('synthesize')['feedback']['reader'], ['Always name the author'])


if __name__ == '__main__':
    unittest.main()
