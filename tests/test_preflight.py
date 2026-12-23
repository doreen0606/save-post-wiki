"""Commands that call models stop before any request when a provider CLI is missing."""
import fcntl
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.models import presets, providers

BETA = presets.default_routes()


def installed(*names):
    return lambda name: f'/usr/bin/{name}' if name in names else None


class RequireClisTests(unittest.TestCase):
    def test_passes_when_every_stage_cli_is_installed(self):
        with patch.object(presets.shutil, 'which', installed('codex', 'agy', 'claude')):
            presets.require_clis(BETA, list(BETA))

    def test_names_the_preset_the_missing_cli_and_its_stages(self):
        with patch.object(presets.shutil, 'which', installed('codex', 'claude')), \
                self.assertRaises(RuntimeError) as caught:
            presets.require_clis(BETA, list(BETA))
        message = str(caught.exception)
        self.assertIn('目前的 Free Beta 組合需要 agy（寫筆記、主題整合）', message)
        self.assertIn('或執行 spw models 改用你有權限的模型', message)

    def test_only_checks_the_stages_a_command_uses(self):
        with patch.object(presets.shutil, 'which', installed('codex')):
            presets.require_clis(BETA, ['classify'])

    def test_customized_routes_are_not_called_a_preset(self):
        routes = dict(BETA, classify=['claude', 'claude-haiku-5-5', 'default'])
        with patch.object(presets.shutil, 'which', installed()), self.assertRaises(RuntimeError) as caught:
            presets.require_clis(routes, ['classify'])
        self.assertTrue(str(caught.exception).startswith('目前的模型設定需要 claude（分類）'))

    def test_requirement_line_marks_missing_clis(self):
        with patch.object(presets.shutil, 'which', installed('codex', 'claude')):
            line = presets.requirement(BETA)
        self.assertEqual(line, '模型：Free Beta 組合（需要 agy、claude、codex；未安裝：agy）。更換請執行 spw models。')


class CommandPreflightTests(unittest.TestCase):
    def run_cli(self, *argv):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(sys, 'argv', ['spw', '--workspace', str(Path(folder) / 'ws'), *argv]), \
                patch.object(presets.shutil, 'which', installed('codex', 'claude')), \
                patch('scripts.models.providers.subprocess.run') as run, \
                patch('sys.stderr', io.StringIO()), self.assertRaises(RuntimeError) as caught:
            cli.main()
        run.assert_not_called()
        return str(caught.exception)

    def test_sync_stops_before_any_request(self):
        self.assertIn('agy', self.run_cli('sync', '--skip-calibrate', '--csv', 'evals/calibrate-threads-posts.csv'))

    def test_rewrite_stops_before_any_request(self):
        self.assertIn('agy', self.run_cli('rewrite'))

    def test_calibrate_only_needs_the_classifier(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(sys, 'argv', ['spw', '--workspace', str(Path(folder) / 'ws'), 'calibrate']), \
                patch.object(presets.shutil, 'which', installed('codex')), \
                patch('cli.calibrate') as calibrate, patch('sys.stderr', io.StringIO()):
            cli.main()
        calibrate.assert_called_once()


class MissingCliAtSpawnTests(unittest.TestCase):
    def test_a_cli_removed_after_the_check_gets_the_install_hint(self):
        with patch.object(providers.subprocess, 'run', side_effect=FileNotFoundError(2, 'No such file', 'agy')), \
                self.assertRaises(providers.ProviderFailure) as caught:
            providers.generate('write', {'sections': []}, BETA)
        self.assertEqual(str(caught.exception), 'Install the agy CLI and retry.')


class WorkspaceLockTests(unittest.TestCase):
    def test_a_busy_workspace_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder) / 'ws'
            workspace.mkdir()
            with (workspace / 'workspace.lock').open('a') as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                with patch.object(sys, 'argv', ['spw', '--workspace', str(workspace), 'metrics']), \
                        patch('sys.stderr', io.StringIO()), self.assertRaises(RuntimeError) as caught:
                    cli.main()
        self.assertEqual(str(caught.exception), '這個工作區正在被另一個 spw 指令使用，請等它結束後再試。')


if __name__ == '__main__':
    unittest.main()
