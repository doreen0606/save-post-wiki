"""Synthesis and grading replies are validated before they are cached or used."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.models.errors import StageFailure
from scripts.notes.writing import check_grade, check_synthesis
from scripts.storage import library
from scripts.storage.library import Library

GRADE = dict(topic='T', scores=[33, 22, 18, 13, 5], fatal=False, issue='ok', evidence='e')


class CheckSynthesisTests(unittest.TestCase):
    def test_accepts_an_overview_with_or_without_a_title(self):
        check_synthesis([dict(overview='建議…', display_title='標題')])
        check_synthesis([dict(overview='建議…')])

    def test_rejects_missing_or_blank_overview_and_extra_items(self):
        for items in ([], [dict(display_title='x')], [dict(overview='  ')], [dict(overview='a'), dict(overview='b')],
                      [dict(overview='a', display_title=['x'])]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                check_synthesis(items)


class CheckGradeTests(unittest.TestCase):
    def test_accepts_a_complete_grade(self):
        check_grade([GRADE], 'T')

    def test_rejects_wrong_topic_scores_or_fields(self):
        for change in (dict(topic='U'), dict(scores=[33, 22, 18, 13]), dict(scores=[36, 22, 18, 13, 5]),
                       dict(scores=[33.0, 22, 18, 13, 5]), dict(fatal='false'), dict(issue=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_grade([dict(GRADE, **change)], 'T')
        with self.assertRaises(ValueError):
            check_grade([{k: v for k, v in GRADE.items() if k != 'evidence'}], 'T')


class CacheTests(unittest.TestCase):
    def test_an_invalid_grade_is_not_cached_and_the_next_run_asks_again(self):
        bad = dict(GRADE, scores=[99, 0, 0, 0, 0])
        replies = iter([([bad], {'usage': {}}), ([GRADE], {'usage': {}})])
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(Path(folder))
            check = lambda items: check_grade(items, 'T')
            with patch.object(library, 'generate', side_effect=lambda *a, **k: next(replies)) as generate:
                with self.assertRaises(StageFailure):
                    lib.infer('grade', {'topics': [{'topic': 'T'}]}, check)
                self.assertEqual(lib.db.execute('select count(*) from cache').fetchone()[0], 0)
                self.assertEqual(lib.infer('grade', {'topics': [{'topic': 'T'}]}, check), [GRADE])
            self.assertEqual(generate.call_count, 2)
            lib.db.close()


if __name__ == '__main__':
    unittest.main()
