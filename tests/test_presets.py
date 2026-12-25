import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli
from scripts.i18n import set_language
from scripts.models import setup
from scripts.storage.library import Library


def passed_entry(lib, stage, routes, *args):
    return dict(stage=stage, route=routes[stage], status='passed', reported_model=routes[stage][1])


class PresetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(set_language, 'zh-TW')
        self.root = Path(folder.name)
        self.workspace = self.root/'workspace'
        self.path = self.workspace/'routes.json'
        for mock in (patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root/'config')),
                     patch.object(setup.menu, 'interactive', return_value=True),
                     patch.object(setup, 'verify', side_effect=passed_entry)):
            self.addCleanup(mock.stop)
            mock.start()
        self.verify = setup.verify

    def run_setup(self, answers, *args, command='setup'):
        argv = ['cli.py', '--workspace', str(self.workspace), command, *args]
        with patch.object(sys, 'argv', argv), \
                patch.object(setup.menu, 'select', side_effect=answers) as select:
            cli.main()
        return select

    def saved(self):
        return json.loads(self.path.read_text())

    def test_presets_cover_every_stage_with_valid_routes(self):
        presets = setup.load_presets()
        self.assertEqual(set(presets), {'claude', 'codex', 'beta'})
        for preset in presets.values():
            self.assertEqual(set(preset['routes']), set(setup.STAGES))
            for stage, route in preset['routes'].items():
                setup.validate_route(stage, route)
        for name in ('claude', 'codex'):
            self.assertEqual({r[0] for r in presets[name]['routes'].values()}, {name})
        self.assertEqual({r[0] for r in presets['beta']['routes'].values()}, {'claude', 'codex', 'agy'})
        self.assertEqual([p['label'] for p in presets.values()], ['Claude', 'Codex', 'Free Beta'])

    def test_first_setup_offers_presets_once(self):
        self.run_setup(['claude', 'v'], '--language', 'en')
        self.assertEqual(self.saved(), setup.load_presets()['claude']['routes'])
        self.assertEqual(self.verify.call_count, len(setup.STAGES))
        self.run_setup([], '--language', 'zh-TW').assert_not_called()

    def test_keep_and_cancel_do_not_verify_or_save(self):
        for answers in ([setup.KEEP], [None], ['beta', 'q']):
            self.workspace = self.root/str(len(list(self.root.iterdir())))
            self.path = self.workspace/'routes.json'
            self.run_setup(answers, '--language', 'en')
            self.assertFalse(self.path.exists())
        self.verify.assert_not_called()

    def test_failed_verification_keeps_saved_language(self):
        self.verify.side_effect = lambda lib, stage, routes, *args: dict(
            passed_entry(lib, stage, routes), status='failed', error='Sign in to the provider CLI and retry.')
        with self.assertRaises(ValueError):
            self.run_setup(['claude', 'v'], '--language', 'en')
        self.assertFalse(self.path.exists())
        lib = Library(self.workspace)
        self.addCleanup(lib.db.close)
        self.assertEqual(lib.get('language'), 'en')

    def test_non_interactive_setup_never_asks(self):
        with patch.object(setup.menu, 'interactive', return_value=False):
            self.run_setup([], '--language', 'en').assert_not_called()

    def test_apply_preset_from_models_menu_then_adjust(self):
        self.run_setup([setup.PRESET, 'beta', 'grade', 'claude', 'claude-sonnet-5-5', 'low',
                        setup.DONE, 'v'], command='models')
        expected = dict(setup.load_presets()['beta']['routes'], grade=['claude', 'claude-sonnet-5-5', 'low'])
        self.assertEqual(self.saved(), expected)
        self.assertEqual(self.verify.call_count, len(setup.STAGES))

    def test_cursor_starts_on_the_preset_of_the_only_installed_cli(self):
        cases = [({'claude'}, 'claude'), ({'codex'}, 'codex'), ({'agy'}, setup.KEEP),
                 ({'claude', 'codex'}, setup.KEEP)]
        for number, (installed, default) in enumerate(cases):
            self.workspace = self.root/f'cursor-{number}'
            with patch.object(setup.shutil, 'which', side_effect=lambda name: name if name in installed else None):
                select = self.run_setup([setup.KEEP], '--language', 'zh-TW')
            _, options, cursor = select.call_args.args
            self.assertEqual(cursor, default)
            if 'agy' not in installed:
                self.assertIn('未安裝：agy', dict(options)['beta'])
