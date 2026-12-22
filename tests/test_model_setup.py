import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli
from scripts.models import setup
from scripts.models.providers import ProviderFailure
from scripts.storage.library import Library


class SetupRoutesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.workspace = self.root/'workspace'
        self.path = self.workspace/'routes.json'
        for mock in (patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root/'config')),
                     patch.object(setup.shutil, 'which', return_value='fake'),
                     patch.object(setup.menu, 'interactive', return_value=False),
                     patch.object(setup.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '1.0.0', ''))):
            mock.start()
            self.addCleanup(mock.stop)
        self.grade = dict(topic='Worker handoffs', scores=[1]*5, fatal=True, issue='Test', evidence='Test')
        self.generate = patch.object(setup, 'generate')
        self.model = self.generate.start()
        self.addCleanup(self.generate.stop)
        self.model.return_value = ([self.grade], {'usage': {}, 'reported_model': None})

    def run_setup(self, *args):
        with patch.object(sys, 'argv', ['cli.py', '--workspace', str(self.workspace), 'setup', *args]):
            cli.main()

    def test_fixed_inputs_effort_and_reopen(self):
        for effort in ('low', 'high'):
            self.run_setup('--route', 'grade', 'codex', 'test-model', effort, '--verify')
        first, second = self.model.call_args_list
        self.assertEqual(first.args[1], second.args[1])
        lib = Library(self.workspace)
        self.addCleanup(lib.db.close)
        self.assertEqual(lib.routes['grade'], ['codex', 'test-model', 'high'])
        entries = [json.loads(row[0]) for row in lib.db.execute("select data from audit where kind='route_verification'")]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]['input_digest'], entries[1]['input_digest'])
        self.assertEqual(entries[1]['scores'], [1]*5)
        self.assertEqual(lib.db.execute("select count(*) from audit where kind='model_call'").fetchone()[0], 0)
        self.assertFalse((self.root/'config').exists())

    def test_failure_preserves_batch_and_successful_prior_route(self):
        self.run_setup('--route', 'grade', 'codex', 'available', 'low', '--verify')
        old = self.path.read_bytes()
        self.model.side_effect = [self.model.return_value, ProviderFailure('Access denied', {})]
        with self.assertRaises(ValueError):
            self.run_setup('--route','grade','codex','available','high',
                           '--route','write','codex','private','medium','--verify')
        self.assertEqual(self.path.read_bytes(), old)

    def test_cancel_and_interactive_save(self):
        for choice in ['q', 'v']:
            with patch('builtins.input', side_effect=['grade','codex','test-model','low','',choice]):
                self.run_setup('--models')
            self.assertEqual(self.path.exists(), choice == 'v')
        self.model.assert_called_once()

    def test_errors(self):
        args = ('--route', 'grade', 'codex', 'test-model', 'medium', '--verify')
        with patch.object(setup.shutil, 'which', return_value=None), self.assertRaises(ValueError):
            self.run_setup(*args)
        for invalid in [([], {}), ([dict(self.grade, scores=[99]*5)], {}),
                        ([self.grade], {'reported_model':'unexpected'})]:
            self.model.return_value = invalid
            with self.assertRaises(ValueError):
                self.run_setup(*args)
        self.model.side_effect = subprocess.TimeoutExpired([], 1)
        with self.assertRaises(ValueError):
            self.run_setup(*args)
        with self.assertRaises(ValueError):
            self.run_setup('--route', 'grade','agy','gemini','invalid','--verify')
        self.assertFalse(self.path.exists())
