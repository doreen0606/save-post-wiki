"""Quotes in a grade are looked up in the text they cite."""
import unittest

from scripts.notes.evidence import check_quotes, missing_quotes, quote_lines, trusted_grade
from scripts.notes.writing import export_preview
from tests.drafting import FAIL, DraftingTestCase

MATERIALS = [dict(source=dict(id='a', text='PR 控制在\n300 行以內', author='ann', date='2026-01-01', url='https://example.com/a',
                              references=[dict(url='https://docs.example.com', finding='Large changes hide defects.')]),
                  classification={})]


def found(source: str, quote: str) -> bool:
    grade = check_quotes(dict(evidence=[dict(source=source, quote=quote)]), MATERIALS, 'The draft says 500 lines.')
    return grade['evidence'][0]['found']


class CheckQuotesTests(unittest.TestCase):
    def test_a_quote_must_appear_in_the_text_it_cites(self) -> None:
        cases = [('a', 'PR 控制在 300 行以內', True), ('a', 'ann', True), ('draft', '500 lines', True),
                 ('https://docs.example.com', 'hide defects', True),
                 ('a', 'PR 必須由兩人審查', False), ('a', '500 lines', False), ('unknown', '300 行', False), ('a', '', False)]
        for source, quote, expected in cases:
            with self.subTest(source=source, quote=quote):
                self.assertEqual(found(source, quote), expected)

    def test_quotes_that_were_not_found_are_kept_from_the_writer(self) -> None:
        grade = dict(issue='i', evidence=[dict(source='a', quote='x', found=False), dict(source='a', quote='y', found=True)])
        self.assertEqual(trusted_grade(grade), dict(issue='i', evidence=[dict(source='a', quote='y')]))
        self.assertIsNone(trusted_grade(None))

    def test_grades_saved_before_this_check_are_shown_unchanged(self) -> None:
        cases = [('old text', ['old text']), (['one', 'two'], ['- one', '- two']),
                 ([{'source_id': 'a', 'phrase': 'x'}], ["- {'source_id': 'a', 'phrase': 'x'}"])]
        for evidence, lines in cases:
            with self.subTest(evidence=evidence):
                grade = dict(evidence=evidence)
                self.assertEqual(quote_lines(grade), lines)
                self.assertEqual(trusted_grade(grade), grade)
                self.assertEqual(missing_quotes(grade), 0)


class DashboardTests(DraftingTestCase):
    def test_the_dashboard_marks_a_quote_that_does_not_exist(self) -> None:
        self.scores['Alpha'] = FAIL
        self.evidence = [dict(source='Alpha', quote='Alpha'), dict(source='Alpha', quote='never written')]
        self.draft()
        page = export_preview(self.lib).read_text()
        self.assertIn('- 「Alpha」（Alpha）\n', page)
        self.assertIn('- 「never written」（Alpha）：找不到這段引文', page)
        self.draft(repair=True)
        self.assertEqual(self.sent('write')['feedback']['grader']['evidence'], [dict(source='Alpha', quote='Alpha')])


if __name__ == '__main__':
    unittest.main()
