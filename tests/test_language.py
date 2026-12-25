"""The interface follows the workspace language, and every message has an English version."""
import contextlib
import io
import os
import string
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.cli_help import EXAMPLES
from scripts.i18n import set_language, tr, workspace_language
from scripts.locales.en import MESSAGES, METAVARS
from scripts.storage.library import Library
from tests.messages import CHINESE, ROOT, calls_with_chinese, other_chinese, shown_messages, source_files
from tests.test_docs import parse

# Chinese that is stored, matched against a page or CSV, or written to notes, so tr() must not change it.
KEPT = {
    'cli.py': {'校準示例', '公開合成示例', '收藏知識庫', '預設', '個人化', '語言 / Language', '語言 / Language: zh-TW, en'},
    'scripts/cli_help.py': {"argument (?:指令|動作|COMMAND|ACTION): invalid choice: '([^']*)' \\(choose from (.+)\\)"},
    'scripts/i18n.py': {'繁體中文（zh-TW）'},
    'scripts/models/setup.py': {'學習'},
    'scripts/notes/review.py': {'翻譯', '查看動態', '回覆 ', '（\\1/\\2）'},
    'scripts/storage/library.py': {'使用者指定歸類；原始判定保留於對照紀錄。'},
}
# Whole files that read platform pages or render notes, whose text has its own language rules.
SKIPPED = {'scripts/collection/sources.py', 'scripts/collection/thread_detail.py', 'scripts/evaluation/eval_pairs.py',
           'scripts/notes/note_tags.py', 'scripts/notes/writing.py'}
COMMANDS = ['', 'setup', 'models', 'models preset', 'models set', 'models test', 'calibrate', 'sync', 'usage',
            'confirm', 'rewrite', 'publish', 'metrics']


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


class CatalogTests(unittest.TestCase):
    def test_every_message_has_an_english_version_and_none_is_left_over(self):
        shown = set().union(*map(shown_messages, source_files()))
        stored = KEPT['scripts/storage/library.py']
        self.assertEqual(shown - set(MESSAGES), set())
        self.assertEqual(set(MESSAGES) - shown - stored, set())
        names = set().union(*(calls_with_chinese(path, {'metavar'}) for path in source_files()))
        self.assertEqual(names, set(METAVARS))

    def test_translations_keep_placeholders_and_contain_no_chinese(self):
        for chinese, english in {**MESSAGES, **METAVARS}.items():
            with self.subTest(message=chinese):
                self.assertEqual(placeholders(chinese), placeholders(english))
                self.assertNotRegex(english, CHINESE)

    def test_chinese_outside_the_catalog_is_deliberate(self):
        for path in source_files():
            name = str(path.relative_to(ROOT))
            if name not in SKIPPED:
                self.assertEqual(other_chinese(path) - KEPT.get(name, set()), set(), name)


class LanguageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.workspace = self.root / 'workspace'
        env = patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root / 'config'))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(set_language, 'zh-TW')

    def run_cli(self, *args, answers=(), terminal=False):
        """Run through entry() and return everything printed, including the exit message."""
        out = io.StringIO()
        with patch.object(sys, 'argv', ['spw', *args]), patch('sys.stdin.isatty', return_value=terminal), \
                patch('builtins.input', side_effect=list(answers)), patch('cli.enable_progress'), \
                patch('cli.enable_line_editing'), patch('cli.require_clis'), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                cli.entry()
            except SystemExit as stop:
                out.write(str(stop.code or ''))
        return out.getvalue()

    def setup_english(self):
        return self.run_cli('setup', '--workspace', str(self.workspace), '--vault', str(self.root / 'vault'), '--language', 'en')

    def test_setup_switches_the_interface_at_once_and_for_later_commands(self):
        self.assertIn('Setup complete', self.setup_english())
        self.assertIn('Next  spw sync', self.run_cli())
        self.assertIn('There are no posts to confirm yet', self.run_cli('confirm'))
        self.run_cli('setup', '--language', 'zh-TW')
        self.assertIn('下一步  spw sync', self.run_cli())

    def test_help_is_english_for_every_command(self):
        self.setup_english()
        for command in COMMANDS:
            with self.subTest(command=command):
                text = self.run_cli(*command.split(), '-h')
                self.assertIn('Usage', text)
                self.assertNotRegex(text, CHINESE)

    def test_argument_errors_are_english(self):
        self.setup_english()
        for args, expected in ((['nope'], 'There is no "nope" command'), (['sync', '--limit', '0'], 'greater than 0'),
                               (['confirm', '1', '--intent', 'x'], 'choose from: Learning, Inspiration, Tool, Resource'),
                               (['models', 'nope'], 'There is no "nope" command'), (['sync', '--nope'], 'Unknown arguments: --nope'),
                               (['models', 'set'], 'Missing arguments: STAGE, CLI, MODEL, EFFORT')):
            with self.subTest(args=args):
                text = self.run_cli(*args)
                self.assertIn(expected, text)
                self.assertNotRegex(text, CHINESE)

    def test_english_examples_parse(self):
        set_language('en')
        for command in [tr(example) for examples in EXAMPLES.values() for example in examples]:
            with self.subTest(command=command):
                self.assertNotRegex(command, CHINESE)
                self.assertIsNone(parse(command))

    def test_workspace_option_uses_that_workspace_language(self):
        self.run_cli('setup', '--workspace', str(self.workspace))
        other = self.root / 'other'
        lib = Library(other)
        self.addCleanup(lib.db.close)
        with lib.db:
            lib.put('language', 'en')
        self.assertIn('Usage', self.run_cli('--workspace', str(other), 'sync', '-h'))
        self.assertIn('Usage', self.run_cli(f'--workspace={other}', 'sync', '-h'))
        self.assertIn('用法', self.run_cli('sync', '-h'))

    def test_unreadable_workspace_falls_back_to_the_default_language(self):
        self.assertIsNone(workspace_language(self.workspace))
        self.workspace.mkdir()
        (self.workspace / 'library.sqlite').write_text('not a database, only text that is long enough to be read')
        self.assertIsNone(workspace_language(self.workspace))

    def test_interactive_setup_asks_for_the_language_first(self):
        with patch('cli.menu.interactive', return_value=False):
            text = self.run_cli('setup', answers=['en', str(self.workspace), ''], terminal=True)
        self.assertLess(text.index('語言 / Language'), text.index('Workspace: folder for saved posts'))
        self.assertIn('Setup complete', text)
        self.assertEqual(workspace_language(self.workspace), 'en')

    def test_plural_words_follow_the_number(self):
        set_language('en')
        self.assertEqual(tr('{0} 則貼文', 1), '1 post')
        self.assertEqual(tr('{0} 則貼文', 2), '2 posts')

    def test_daily_flow_shows_no_chinese(self):
        self.setup_english()
        csv = self.root / 'posts.csv'
        csv.write_text('url,author,text\nhttps://example.org/post/one,ann,Panel uses ntfy\n')

        def model(role, payload, routes, instructions=None):
            item = {'classify': lambda: dict(id=payload['sources'][0]['id'], anchor=payload['sources'][0]['id'],
                                             topic='Panel', intent='學習', reason='mechanism', evidence='ntfy'),
                    'write': lambda: dict(anchor=payload['sections'][0]['anchor'], heading='Panel', summary='Mechanism',
                                          points=['ntfy'], feedback='Check it', tools=['ntfy'], tags=['UI']),
                    'synthesize': lambda: dict(overview='Read the source'),
                    'grade': lambda: dict(topic='Panel', scores=[35, 25, 20, 15, 5], fatal=False, issue='', evidence='ntfy')}
            return [item[role]()], dict(usage={}, request_id='test', reported_model=None)

        with patch('scripts.storage.library.generate', side_effect=model):
            shown = [self.run_cli('sync', '--csv', str(csv), '--skip-calibrate'),
                     self.run_cli('confirm', '1', '--intent', 'inspiration'),
                     self.run_cli('rewrite', '1', 'Shorter'), self.run_cli('confirm', '1'),
                     self.run_cli('publish'), self.run_cli('usage', '--details'), self.run_cli('usage', '--last-run'),
                     self.run_cli('metrics'), self.run_cli()]
        self.assertIn('Edited and confirmed post 1: Inspiration / Panel', shown[1])
        self.assertIn('Published', shown[4])
        dashboard = self.workspace / 'review' / 'Evidence' / 'Review dashboard.md'
        shown += [dashboard.read_text(), (dashboard.parent / 'Model usage.md').read_text()]
        for text in shown:
            # The published folder keeps its name, so switching language does not move existing notes.
            self.assertNotRegex(text.replace('收藏知識庫', ''), CHINESE)
        lib = Library(self.workspace)
        self.addCleanup(lib.db.close)
        self.assertEqual(lib.rows()[0][1]['intent'], '靈感')


if __name__ == '__main__':
    unittest.main()
