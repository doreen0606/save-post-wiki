import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli
from scripts.models import setup


def passed_entry(lib, stage, routes, *args):
    return dict(stage=stage, route=routes[stage], status='passed', reported_model=routes[stage][1])


class ModelsCommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name) / 'workspace'
        for mock in (patch.dict(os.environ, XDG_CONFIG_HOME=str(Path(folder.name) / 'config')),
                     patch.object(setup, 'verify', side_effect=passed_entry)):
            mock.start()
            self.addCleanup(mock.stop)
        self.verify = setup.verify

    def run_cli(self, *args):
        err, out = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['cli.py', '--workspace', str(self.workspace), *args]), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue(), err.getvalue()

    def saved(self):
        path = self.workspace / 'routes.json'
        return json.loads(path.read_text()) if path.exists() else None

    def stages_verified(self):
        return [call.args[1] for call in self.verify.call_args_list]

    def test_test_checks_named_stages_and_saves_nothing(self):
        out, _ = self.run_cli('models', 'test', 'grade', 'classify')
        self.assertEqual(self.stages_verified(), ['grade', 'classify'])
        self.assertIn('不會變更設定', out)
        self.assertIsNone(self.saved())

    def test_test_without_stages_checks_every_stage(self):
        self.run_cli('models', 'test')
        self.assertEqual(self.stages_verified(), list(setup.STAGES))

    def test_unknown_stage_is_rejected_before_any_request(self):
        with self.assertRaises(ValueError):
            self.run_cli('models', 'test', 'learn')
        self.verify.assert_not_called()

    def test_set_saves_one_stage_after_it_passes(self):
        self.run_cli('models', 'set', 'grade', 'claude', 'claude-opus-5-6', 'medium')
        self.assertEqual(self.stages_verified(), ['grade'])
        self.assertEqual(self.saved()['grade'], ['claude', 'claude-opus-5-6', 'medium'])

    def test_preset_verifies_and_saves_every_stage(self):
        self.run_cli('models', 'preset', 'beta')
        self.assertEqual(self.saved(), setup.load_presets()['beta']['routes'])
        self.assertEqual(len(self.stages_verified()), len(setup.STAGES))

    def test_unknown_preset_lists_the_choices(self):
        with self.assertRaises(ValueError) as stop:
            self.run_cli('models', 'preset', 'mixed')
        self.assertIn('可選：claude、codex、beta', str(stop.exception))

    def test_bare_models_opens_the_route_editor(self):
        with patch.object(setup, 'pick_routes', return_value=[]) as pick, \
                patch.object(setup.menu, 'interactive', return_value=True):
            self.run_cli('models')
        pick.assert_called_once()

    def test_former_setup_options_still_work_with_a_notice(self):
        _, err = self.run_cli('setup', '--verify')
        self.assertIn('請改用：spw models test', err)
        self.assertEqual(len(self.stages_verified()), len(setup.STAGES))


if __name__ == '__main__':
    unittest.main()
