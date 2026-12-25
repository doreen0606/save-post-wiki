"""Interface language: `tr()` looks up the English text for a message written in Chinese."""
import json
import sqlite3
import string
from collections.abc import Mapping
from contextlib import closing

DEFAULT_LANGUAGE = 'zh-TW'
LANGUAGES = {'zh-TW': '繁體中文（zh-TW）', 'en': 'English (en)'}
_language = DEFAULT_LANGUAGE


class Plural(string.Formatter):
    """Adds `{0:post|posts}`, which writes the number followed by the singular or plural word."""

    def format_field(self, value, spec):
        if '|' in spec:
            one, many = spec.split('|')
            return f'{value} {one if value == 1 else many}'
        return super().format_field(value, spec)


def set_language(language):
    global _language
    _language = language if language in LANGUAGES else DEFAULT_LANGUAGE


def tr(message, /, *args, **values):
    """The message in the interface language, with its placeholders filled in.

    Text without a translation, such as a topic or reason written by a model, is returned unchanged.
    """
    if _language == 'en':
        from scripts.locales.en import MESSAGES
        message = MESSAGES.get(message, message)
    return Plural().vformat(message, args, values) if args or values else message


def metavar(name):
    """The placeholder for an argument in help; English needs a different word here than in a heading."""
    if _language == 'en':
        from scripts.locales.en import METAVARS
        return METAVARS[name]
    return name


def listing(items):
    return tr('、').join(items)


class Labels(Mapping):
    """A module-level table whose Chinese values are translated each time they are read."""

    def __init__(self, values):
        self.source = dict(values)

    def __getitem__(self, key):
        return tr(self.source[key])

    def __iter__(self):
        return iter(self.source)

    def __len__(self):
        return len(self.source)


def workspace_language(workspace):
    """The language saved by `spw setup`, read without changing or locking the workspace."""
    db = workspace.expanduser() / 'library.sqlite'
    if not db.is_file():
        return None
    try:
        with closing(sqlite3.connect(f'{db.resolve().as_uri()}?mode=ro', uri=True)) as con:
            row = con.execute("select value from settings where key='language'").fetchone()
        return json.loads(row[0]) if row else None
    except (sqlite3.Error, ValueError):
        return None  # Only the display language depends on this; opening the workspace reports the problem.
