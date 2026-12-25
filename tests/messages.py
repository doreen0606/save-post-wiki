"""Find the Chinese messages in the source, so tests can compare them with the English catalog."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHINESE = re.compile('[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]')
TABLES = {'Labels', 'tr'}
# Module-level lists whose entries are translated where they are printed.
LISTS = {'GROUPS', 'EXAMPLES', 'ERRORS', 'INTENTS', 'VERBOSE_HELP'}


def source_files():
    return [ROOT / 'cli.py', *(p for p in sorted((ROOT / 'scripts').rglob('*.py')) if 'locales' not in p.parts)]


def chinese(node):
    return {n.value for n in ast.walk(node)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and CHINESE.search(n.value)}


def calls_with_chinese(path, names):
    """Chinese text in the first argument of calls to the named functions."""
    return {text for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names and node.args
            for text in chinese(node.args[0])}


def shown_messages(path):
    """Chinese text passed to tr(), or held in a table that is translated when read."""
    found = calls_with_chinese(path, TABLES)
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in LISTS for t in node.targets):
            found |= chinese(node.value)
    return found


def other_chinese(path):
    """Chinese literals that are neither shown through tr() nor part of a docstring."""
    tree = ast.parse(path.read_text())
    docs = {ast.get_docstring(n, clean=False) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))}
    return chinese(tree) - shown_messages(path) - calls_with_chinese(path, {'metavar'}) - docs
