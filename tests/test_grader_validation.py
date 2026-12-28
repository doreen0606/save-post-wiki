"""The grader is checked against planted errors and the reader's own judgment."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.evaluation import compare, grader_agreement
from scripts.models.providers import stage_instructions
from tests.drafting import FAIL, PASS, DraftingTestCase

ROUTE = ['claude', 'claude-opus-5-6', 'medium']


class RubricTests(unittest.TestCase):
    def test_the_grader_is_not_told_the_pass_thresholds(self) -> None:
        text = stage_instructions('grade')
        for threshold in ('85', '32'):
            self.assertNotIn(threshold, text)


class PlantedErrorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = json.loads(compare.GRADER_FIXTURE.read_text(encoding='utf-8'))

    def test_every_case_changes_the_note_except_the_original(self) -> None:
        for case in self.fixture['cases']:
            with self.subTest(case=case['id']):
                changed = compare.grader_draft(self.fixture, case) != self.fixture['draft']
                self.assertEqual(changed, case['id'] != 'original')

    def test_a_lenient_grader_is_reported_as_missing_every_planted_error(self) -> None:
        def lenient(role, payload, routes, instructions):
            topic = payload['topics'][0]['topic']
            return [dict(topic=topic, scores=[34, 23, 18, 13, 4], fatal=False, issue='ok', evidence=[])], {'usage': {}}
        args = SimpleNamespace(stage='grade', baseline=ROUTE, candidate=ROUTE, candidate_rules=None, repeat=2)
        with patch('scripts.evaluation.compare.generate', side_effect=lenient):
            result = compare.compare(args)
        planted = sum(case['expected_error'] for case in self.fixture['cases'])
        self.assertEqual(len(result['results']), 2 * 2 * len(self.fixture['cases']))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            compare.summarize(result, {})
        baseline = json.loads(out.getvalue().splitlines()[0])
        self.assertEqual((baseline['missed_errors'], baseline['false_alarms']), (2 * planted, 0))
        self.assertEqual(baseline['fidelity']['original'], [34, 34])


class AgreementTests(DraftingTestCase):
    topics = ('Good', 'Lenient', '=Strict', 'Later')

    def test_reads_the_workspace_saved_by_setup(self) -> None:
        self.draft()
        with tempfile.TemporaryDirectory() as folder, patch.dict('os.environ', {'XDG_CONFIG_HOME': folder}):
            config = Path(folder) / 'savepostwiki' / 'workspace'
            config.parent.mkdir()
            config.write_text(str(self.lib.path))
            labels = Path(folder) / 'labels.csv'
            with patch('sys.argv', ['grader_agreement', 'export', str(labels)]), contextlib.redirect_stdout(io.StringIO()):
                grader_agreement.main()
            self.assertEqual(len(labels.read_text(encoding='utf-8-sig').splitlines()), 5)

    def test_labels_are_blind_and_compared_with_the_grades(self) -> None:
        self.scores = {'Good': PASS, 'Lenient': PASS, '=Strict': FAIL, 'Later': PASS}
        self.draft()
        with tempfile.TemporaryDirectory() as folder:
            labels = Path(folder) / 'labels.csv'
            self.assertEqual(grader_agreement.export(self.lib.path, labels), 4)
            text = labels.read_text(encoding='utf-8-sig')
            self.assertNotIn('score', text)
            rows = list(csv.DictReader(io.StringIO(text)))
            self.assertTrue(all(Path(row['draft']).is_file() for row in rows))
            answers = {'Good': 'y', 'Lenient': 'n', "'=Strict": 'Yes', 'Later': ''}
            with labels.open('w', newline='', encoding='utf-8') as handle:
                writer = csv.DictWriter(handle, grader_agreement.FIELDS)
                writer.writeheader()
                writer.writerows(dict(row, acceptable=answers[row['note']]) for row in rows)
            result = grader_agreement.agreement(self.lib.path, labels)
            self.assertEqual(result, dict(compared=3, agreed=1, grader_too_lenient=['Lenient'],
                                          grader_too_strict=['=Strict'], unlabelled=['Later'], changed=[]))
            with self.assertRaises(FileExistsError):
                grader_agreement.export(self.lib.path, labels)


if __name__ == '__main__':
    unittest.main()
