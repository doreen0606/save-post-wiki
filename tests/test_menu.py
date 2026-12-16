import os
import pty
import sys
import unittest
from unittest.mock import patch

from scripts.models import menu, setup

UP, DOWN, ENTER = b'\x1b[A', b'\x1b[B', b'\r'
OPTIONS = [('a', 'A'), ('b', 'B'), ('c', 'C')]


class SelectTests(unittest.TestCase):
    def run_select(self, chunks, **kwargs):
        feed = iter(chunks)
        return menu.choose('t', OPTIONS, lambda: next(feed), lambda text: None, **kwargs)

    def test_arrows_wrap_and_start_at_default(self):
        self.assertEqual(self.run_select([DOWN, ENTER], default='b'), 'c')
        self.assertEqual(self.run_select([UP, ENTER]), 'c')
        self.assertEqual(self.run_select([b'\x1bOB' + DOWN + ENTER]), 'c')
        self.assertEqual(self.run_select([b'j', b'k', ENTER]), 'a')

    def test_cancel_keys(self):
        for key in (b'q', b'\x1b', b'\x04', b''):
            self.assertIsNone(self.run_select([key]))

    def test_terminal_mode_is_restored(self):
        import termios
        main, child = pty.openpty()
        self.addCleanup(os.close, main)
        self.addCleanup(os.close, child)
        before = termios.tcgetattr(child)
        with patch.object(menu.os, 'read', side_effect=KeyboardInterrupt), \
                patch.object(menu.sys, 'stdin') as stdin, patch.object(menu.sys, 'stdout'):
            stdin.fileno.return_value = child
            with self.assertRaises(KeyboardInterrupt):
                menu.select('t', OPTIONS)
        after = termios.tcgetattr(child)
        for state in (before, after):
            state[3] &= ~getattr(termios, 'PENDIN', 0)  # set by the kernel on macOS
        self.assertEqual(after, before)


class MenuRoutesTests(unittest.TestCase):
    ROUTES = {stage: ['codex', 'gpt-6.2-sol', 'default'] for stage in setup.STAGES}

    def edit(self, *answers, typed=()):
        routes = dict(self.ROUTES)
        with patch.object(setup.menu, 'select', side_effect=list(answers)), \
                patch('builtins.input', side_effect=list(typed)):
            return setup.pick_routes(routes), routes

    def test_change_one_stage(self):
        selected, routes = self.edit('learn', 'claude', 'claude-opus-5-5', 'high', setup.DONE)
        self.assertEqual(selected, ['learn'])
        self.assertEqual(routes['learn'], ['claude', 'claude-opus-5-5', 'high'])

    def test_custom_model_id(self):
        _, routes = self.edit('learn', 'claude', setup.CUSTOM, 'default', setup.DONE, typed=['my-model'])
        self.assertEqual(routes['learn'], ['claude', 'my-model', 'default'])

    def test_cancel(self):
        self.assertEqual(self.edit(None)[0], [])
        selected, routes = self.edit('learn', None, None)
        self.assertEqual((selected, routes), ([], self.ROUTES))

    def test_agy_listing(self):
        text = 'Fetching available models...\ngemini-a\tGemini A\ngemini-b\tGemini B\n'
        done = setup.subprocess.CompletedProcess([], 0, text, '')
        with patch.object(setup.shutil, 'which', return_value='x'), \
                patch.object(setup.subprocess, 'run', return_value=done):
            self.assertEqual(setup.agy_models(), ['gemini-a', 'gemini-b'])
