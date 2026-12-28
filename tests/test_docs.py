"""Keep the user and engineering documentation in step with the CLI and the instruction files."""
import argparse
import contextlib
import io
import os
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from scripts.cli_help import EXAMPLES
from scripts.models.providers import PIPELINE_NOTE, RULES, stage_instructions
from scripts.notes.intents import TEMPLATES

ROOT = Path(__file__).resolve().parents[1]
DOCS = ('README.md', 'README.zh-TW.md', 'Engineering.md')


class Parsed(Exception):
    pass


def documented_commands():
    """Every `spw …` example in a code span or an indented code line, with the file it came from."""
    for name in DOCS:
        text = (ROOT / name).read_text()
        spans = re.findall(r'`(spw(?: [^`]*)?)`', text)
        lines = [line.strip() for line in text.splitlines() if line.startswith('    spw')]
        for command in dict.fromkeys(spans + lines):
            # Placeholders such as `models …` or `[--details]` describe syntax rather than a runnable example.
            if '…' not in command and '[' not in command:
                yield name, command


def parse(command):
    """Run the real CLI parser on a command and stop before any work happens; return the parser error, if any."""
    original = argparse.ArgumentParser.parse_args

    def stop_after_parsing(self, *args, **kwargs):
        raise Parsed(original(self, *args, **kwargs))

    err = io.StringIO()
    # An empty config folder keeps the reader's own workspace, and its language, out of the tests.
    with tempfile.TemporaryDirectory() as config, patch.dict(os.environ, XDG_CONFIG_HOME=config), \
            patch.object(sys, 'argv', shlex.split(command)), \
            patch.object(argparse.ArgumentParser, 'parse_args', stop_after_parsing), \
            contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        try:
            cli.main()
        except Parsed:
            return None
        except SystemExit:
            return err.getvalue().strip().splitlines()[0]
    return None


class DocumentedCommandTests(unittest.TestCase):
    def test_every_documented_command_parses(self):
        commands = list(documented_commands())
        self.assertGreater(len(commands), 20)
        for name, command in commands:
            error = parse(command)
            # A bare mention in prose, such as `spw rewrite`, may omit required arguments.
            if error and '缺少參數' not in error:
                self.fail(f'{name}: `{command}` → {error}')

    def test_parser_rejects_an_unknown_option(self):
        self.assertIn('不認得的參數：--yes-please', parse('spw sync --yes-please'))

    def test_every_help_example_parses(self):
        for command in (c for examples in EXAMPLES.values() for c in examples):
            with self.subTest(command=command):
                self.assertIsNone(parse(command))

    def test_relative_links_point_to_files(self):
        for name in DOCS:
            for link in re.findall(r'\]\(([^)#\s]+)', (ROOT / name).read_text()):
                if not link.startswith('http'):
                    self.assertTrue((ROOT / link).exists(), f'{name} links to missing {link}')


class InstructionFileTests(unittest.TestCase):
    def test_each_instruction_file_names_its_stage_and_validator(self):
        for path in [*RULES.values(), *TEMPLATES.values()]:
            notes = [line for line in (ROOT / path).read_text().splitlines() if line.startswith(PIPELINE_NOTE)]
            self.assertEqual(len(notes), 1, path)
            self.assertRegex(notes[0], r'`\w+\(\)`', path)

    def test_pipeline_notes_never_reach_the_model(self):
        for role in RULES:
            text = stage_instructions(role)
            self.assertNotIn('Pipeline:', text)
            self.assertFalse(text.startswith('\n'), role)


if __name__ == '__main__':
    unittest.main()
