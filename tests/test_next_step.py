"""Guidance after each command and on a bare spw."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.screens import workspace_rows
from scripts.storage.library import Library


def item(id, topic='T'):
    return dict(id=id, anchor=id, topic=topic, intent='學習', reason='r', evidence='text')


GOOD = dict(topic='T', scores=[35, 25, 20, 15, 5], fatal=False, issue='', evidence='')


class NextStepTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)

    def library(self):
        lib = Library(self.path)
        self.addCleanup(lib.db.close)
        return lib

    def test_reads_a_workspace_whose_path_has_uri_characters(self):
        self.path = self.path / 'a?b#c%20d'
        lib = self.library()
        lib.add([dict(id='a', text='text', example=False)])
        lib.classify([item('a')])
        self.assertEqual(cli.next_step(self.path), 'confirm')
        self.assertEqual(workspace_rows(self.path)[1], ('收藏', '1 則，1 則待確認'))

    def test_follows_the_workflow(self):
        self.assertEqual(cli.next_step(self.path / 'missing'), 'sync')
        lib = self.library()
        self.assertEqual(cli.next_step(self.path), 'sync')
        lib.add([dict(id='a', text='text', example=False)])
        lib.classify([item('a')])
        self.assertEqual(cli.next_step(self.path), 'confirm')
        lib.decide('a')
        with lib.db:
            lib.put('preview', dict(grades={'T': dict(GOOD, fatal=True)}, fingerprint='f'))
        self.assertEqual(cli.next_step(self.path), 'rewrite')
        with lib.db:
            lib.put('preview', dict(grades={'T': GOOD}, fingerprint='f'))
        self.assertEqual(cli.next_step(self.path), 'publish')
        with lib.db:
            lib.audit('approved', dict(fingerprint='f'))
        self.assertEqual(cli.next_step(self.path), 'sync')

    def run_cli(self, *argv):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['spw', '--workspace', str(self.path), *argv]), \
                contextlib.redirect_stdout(out), patch('sys.stderr', io.StringIO()), \
                patch('sys.stdin.isatty', return_value=False):
            cli.main()
        return out.getvalue()

    def test_review_on_an_empty_workspace_points_to_sync(self):
        self.assertIn('還沒有收藏可以確認，請先執行 spw sync。', self.run_cli('confirm'))

    def test_decide_reports_what_it_confirmed(self):
        lib = self.library()
        lib.add([dict(id='a', text='text', example=False)])
        lib.classify([item('a')])
        lib.db.close()
        self.assertIn('已確認第 1 則：學習／T', self.run_cli('confirm', '1'))
        self.assertIn('已修改並確認第 1 則：學習／U', self.run_cli('confirm', '1', '--topic', 'U'))


if __name__ == '__main__':
    unittest.main()
