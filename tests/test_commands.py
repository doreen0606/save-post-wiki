import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.i18n import set_language
from scripts.storage.library import Library


# Model calls are mocked, so the provider CLIs need not be installed.
@patch('cli.require_clis', lambda *args, **kwargs: None)
class CommandFlowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.workspace = self.root / 'workspace'
        env = patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root / 'config'))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(set_language, 'zh-TW')
        self.run_cli('setup', '--workspace', str(self.workspace), '--vault', str(self.root/'vault'))
        self.lib = Library(self.workspace)
        self.addCleanup(self.lib.db.close)

    def run_cli(self, *args):
        with patch.object(sys, 'argv', ['cli.py', *args]), patch('sys.stdin.isatty', return_value=False):
            cli.main()

    def test_calibration_sync_confirm_and_rewrite(self):
        csv = self.root/'panel.csv'
        csv.write_text('url,author,date,text\nhttps://example.org/post/panel,author,today,Panel uses ntfy\n')
        def model(role, payload, routes, instructions=None):
            if role == 'classify':
                s, = payload['sources']
                item = dict(id=s['id'], anchor=s['id'], topic='Panel', intent='學習',
                            reason='mechanism', evidence='ntfy')
            elif role == 'write':
                section, = payload['sections']
                item = dict(anchor=section['anchor'], heading='Panel', summary='Mechanism', points=['ntfy'],
                            feedback='Check the source', tools=['ntfy'], tags=['UI'])
            elif role == 'synthesize':
                item = dict(overview='Read the source')
            elif role == 'grade':
                item = dict(topic='Panel', scores=[35,25,20,15,5], fatal=False, issue='', evidence='ntfy')
            else:
                self.fail(role)
            return [item], dict(usage={}, request_id='test', reported_model=None)
        with patch('scripts.storage.library.generate',side_effect=model) as provider:
            with patch('builtins.input',side_effect=['c','']):
                self.run_cli('sync','--csv',str(csv))
            self.assertFalse(self.lib.rows())
            self.assertTrue(self.lib.has_preferences())
            self.assertIsNone(self.lib.get('preview'))
            self.run_cli('sync','--csv',str(csv))
            self.assertEqual(sum(c.args[0]=='classify' for c in provider.call_args_list),1)
            self.run_cli('confirm','1')
            provider.reset_mock()
            self.run_cli('confirm','--restart')
            provider.assert_not_called()
            self.assertFalse(self.lib.rows()[0][2])
            self.assertTrue(self.lib.rows(training=True)[0][2])
            preview = self.lib.get('preview')
            preview['grades']['Panel']['fatal'] = True
            preview['grades']['Panel']['issue'] = 'Missing attribution'
            with self.lib.db:
                self.lib.put('preview', preview)
            # Storing a change request rewrites the note right away.
            self.run_cli('rewrite','1','fix link')
            writer = next(c for c in provider.call_args_list if c.args[0]=='write')
            self.assertEqual(writer.args[1]['feedback']['grader']['issue'], 'Missing attribution')
            self.assertEqual(writer.args[1]['feedback']['reader'], ['fix link'])
            provider.reset_mock()
            self.run_cli('rewrite','1','cite author','--keep')
            writer = next(c for c in provider.call_args_list if c.args[0]=='write')
            self.assertCountEqual(writer.args[1]['feedback']['reader'], ['fix link','cite author'])
            self.run_cli('confirm','1')
            self.run_cli('publish')
            self.assertTrue(list((self.root/'vault').rglob('*.md')))
            self.assertEqual(self.lib.get('one_time_feedback'),{})
            self.assertEqual(self.lib.get('writing_feedback'),{'Panel':['cite author']})
            provider.reset_mock()
            self.run_cli('rewrite')
            provider.assert_not_called()
            self.run_cli('setup','--language','en')
            with self.assertRaises(ValueError):
                self.run_cli('publish')
            self.run_cli('rewrite')
            self.assertTrue(provider.call_args_list)
            self.assertTrue(all(c.args[1]['output_language']=='en' for c in provider.call_args_list))
            self.run_cli('publish')
            note, = (self.root/'vault').rglob('*.md')
            self.assertIn('## Summary and recommendation',note.read_text())
            self.assertIn('intent: ["Learning"]',note.read_text())
            self.run_cli('setup','--language','zh-TW')
            self.run_cli('rewrite')
            self.run_cli('publish')
            self.assertIn('## 摘要與最佳建議',note.read_text())

    def test_skip_calibrate_bypasses_prompt_and_calibration(self):
        with patch('builtins.input', side_effect=AssertionError), patch('cli.pages',return_value=iter([([], 'complete')])):
            self.run_cli('sync','--skip-calibrate')
        self.assertFalse(self.lib.has_preferences())
