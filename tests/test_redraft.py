import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli
from scripts.notes import writing

MANY = writing.REDRAFT_CONFIRM_THRESHOLD + 1


class ConfirmRedraftTests(unittest.TestCase):
    def confirm(self, count, allow=False, tty=False, answer=''):
        with patch('sys.stdin.isatty', return_value=tty), \
                patch('builtins.input', return_value=answer) as ask:
            writing.confirm_redraft(count, allow, 'sync')
        return ask

    def test_few_redrafts_never_ask(self):
        self.confirm(writing.REDRAFT_CONFIRM_THRESHOLD, tty=True).assert_not_called()

    def test_without_terminal_requires_allow_redraft(self):
        with self.assertRaises(ValueError) as stop:
            self.confirm(MANY)
        self.assertIn(f'{MANY} 個已有草稿的主題', str(stop.exception))
        self.assertIn('確認後請執行：spw sync --allow-redraft', str(stop.exception))
        self.confirm(MANY, allow=True).assert_not_called()

    def test_terminal_asks_and_respects_the_answer(self):
        self.assertEqual(self.confirm(MANY, tty=True, answer='y').call_count, 1)
        with self.assertRaises(ValueError) as stop:
            self.confirm(MANY, tty=True, answer='')
        self.assertEqual(str(stop.exception), '已取消，草稿未變更。')


# Model calls are mocked, so the provider CLIs need not be installed.
@patch('cli.require_clis', lambda *args, **kwargs: None)
class RedraftFlagTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name) / 'workspace'
        env = patch.dict(os.environ, XDG_CONFIG_HOME=str(Path(folder.name) / 'config'))
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, *args):
        argv = ['cli.py', '--workspace', str(self.workspace), *args]
        err = io.StringIO()
        with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err), \
                patch('cli.make_preview') as preview, patch('cli.export_preview'), \
                patch('cli.Library.classify'):
            cli.main()
        return preview, err.getvalue()

    def test_revise_passes_allow_redraft(self):
        preview, _ = self.run_cli('revise', '--allow-redraft')
        self.assertEqual(preview.call_args.args[1:], (False, True))

    def test_yes_still_skips_calibration_with_a_rename_notice(self):
        with patch.object(sys, 'argv', ['cli.py', '--workspace', str(self.workspace), 'sync', '--yes']), \
                patch('cli.sync') as sync, contextlib.redirect_stderr(io.StringIO()) as err:
            cli.main()
        self.assertTrue(sync.call_args.args[1].skip_calibrate)
        self.assertIn('--yes 已改名為 --skip-calibrate', err.getvalue())


if __name__ == '__main__':
    unittest.main()


class IndexRemovedTests(unittest.TestCase):
    def test_decide_index_is_ignored_with_a_notice(self):
        with tempfile.TemporaryDirectory() as folder:
            argv = ['cli.py', '--workspace', str(Path(folder) / 'ws'), 'decide', '1', '--index', 'X']
            err = io.StringIO()
            with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err), \
                    patch('cli.Library.rows', return_value=[({'id': 'a'}, {'topic': 'T'}, 0)]), \
                    patch('cli.Library.decide') as decide, patch('cli.fingerprint'), patch('cli.export_preview'):
                cli.main()
        self.assertIn('索引已移除，--index 會被忽略。', err.getvalue())
        self.assertEqual(decide.call_args.args, ('a', None, None, None, None))
