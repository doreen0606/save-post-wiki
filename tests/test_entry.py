import contextlib
import io
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


class EntryPointTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root / 'config'))
        env.start()
        self.addCleanup(env.stop)

    def run_bare(self):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['spw']), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_spw_script_points_to_the_entry_function(self):
        target = re.search(r'^spw = "cli:(\w+)"$', (ROOT / 'pyproject.toml').read_text(), re.M).group(1)
        self.assertIs(getattr(cli, target), cli.entry)

    def test_bare_command_suggests_setup_then_sync(self):
        self.assertIn('下一步  spw setup', self.run_bare())
        config = self.root / 'config' / 'savepostwiki' / 'workspace'
        config.parent.mkdir(parents=True)
        config.write_text(str(self.root / 'workspace'))
        self.assertIn('下一步  spw sync', self.run_bare())

    def test_entry_reports_errors_without_traceback(self):
        with patch.object(cli, 'main', side_effect=ValueError('請先執行 setup。')):
            with self.assertRaises(SystemExit) as stop:
                cli.entry()
        self.assertEqual(stop.exception.code, '請先執行 setup。')


if __name__ == '__main__':
    unittest.main()
