"""The hidden metrics command and its opt-in baseline request."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.storage.library import Library


def item(id, topic='T', intent='學習'):
    return dict(id=id, anchor=id, topic=topic, intent=intent, reason='r', evidence='text')


class MetricsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name))
        self.addCleanup(self.lib.db.close)
        self.lib.add([dict(id='a', text='text', example=False)])

    def classify(self):
        with patch('scripts.storage.library.generate', return_value=([item('a')], {'usage': {}})) as generate:
            self.lib.classify()
        return generate.call_count

    def show(self, switch=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.metrics(self.lib, switch)
        return out.getvalue()

    def test_no_baseline_request_unless_measurement_is_on(self):
        with self.lib.db:
            self.lib.put('rules', ['偏好'])
        self.assertEqual(self.classify(), 1)

    def test_measurement_on_adds_one_request_and_reports_matches(self):
        with self.lib.db:
            self.lib.put('rules', ['偏好'])
        self.assertIn('量測已開啟', self.show('on'))
        self.assertEqual(self.classify(), 2)
        self.lib.decide('a', topic='Other')
        report = self.show()
        self.assertIn('已確認、可比較的貼文：1 則', report)
        self.assertIn('用途吻合：預設 1/1 → 個人化 1/1', report)
        self.assertIn('標題吻合：預設 0/1 → 個人化 0/1', report)

    def test_empty_report_says_how_to_start(self):
        report = self.show()
        self.assertIn('量測：關閉（spw metrics on 開啟）', report)
        self.assertIn('還沒有可比較的貼文', report)

    def test_metrics_is_hidden_from_help(self):
        out = io.StringIO()
        # A temporary configuration folder, so the reader's own language does not carry over to other tests.
        with tempfile.TemporaryDirectory() as config, patch.dict('os.environ', XDG_CONFIG_HOME=config), \
                patch('sys.argv', ['spw', '-h']), contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.main()
        self.assertNotIn('metrics', out.getvalue())


if __name__ == '__main__':
    unittest.main()
