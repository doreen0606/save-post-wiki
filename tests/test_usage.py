import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from scripts.models.usage import counters, evidence_report, events, render

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)


def record(effort='medium', usage=None, **changes):
    row = dict(role='grade', route=['codex', 'fixture-model', effort],
               utc=(NOW - timedelta(hours=1)).isoformat(), usage=usage,
               cache_hit=False, refs=['first', 'second'])
    return dict(row, **changes)


def seed(db, rows):
    db.execute('create table audit(seq integer primary key, kind text, data text)')
    db.executemany("insert into audit(kind,data) values ('model_call',?)",
                   [(json.dumps(row),) for row in rows])
    db.commit()


def cli(path, *args):
    return subprocess.run([sys.executable, '-B', str(ROOT/'cli.py'), '--workspace',
                           str(path), 'usage', *args], capture_output=True, text=True)


class UsageTests(unittest.TestCase):
    def test_end_to_end(self):
        rows = [record(usage=dict(input_tokens=100, output_tokens=20)),
                record('high', status='failed', request_id='failed-id'),
                record(cache_hit=True)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            database = path/'library.sqlite'
            with sqlite3.connect(database) as db:
                seed(db, rows)
                evidence = evidence_report(db)
            db.close()
            before = database.read_bytes()
            result = cli(path, '--stage', 'grade', '--details')
            self.assertEqual(result.returncode, 0, result.stderr)
            for expected in ('已知 tokens 120', '1/2 (50%)', '1/3 (33%)',
                             'fixture-model / high', 'fixture-model / medium',
                             'failed-id', 'first, second', 'local hit'):
                self.assertIn(expected, result.stdout)
                self.assertIn(expected, evidence)
            self.assertEqual(database.read_bytes(), before)
            self.assertEqual(list(path.iterdir()), [database])

    def test_interval_and_stage(self):
        start = NOW - timedelta(days=7)
        stamps = [start-timedelta(microseconds=1), start, NOW-timedelta(microseconds=1), NOW]
        with sqlite3.connect(':memory:') as db:
            seed(db, [record(utc=t.isoformat()) for t in stamps] + [record(role='learn')])
            selected = list(events(db, 'grade', start, NOW))
            self.assertEqual([r['utc'] for r in selected], [t.isoformat() for t in stamps[1:3]])

    def test_counter_mapping_and_partial_averages(self):
        raw = dict(input_tokens=10022, output_tokens=16, thinking_tokens=14,
                   total_tokens=10038, cache_read_tokens=0)
        self.assertEqual(counters('agy', raw), dict(input=10022, output=16, cached=0, reasoning=14))
        self.assertEqual(counters('codex', dict(input_tokens=0, cached_input_tokens=0,
                                                reasoning_output_tokens=5)),
                         dict(input=0, cached=0, reasoning=5))
        self.assertEqual(counters('unknown', raw), {})
        report = render([record(usage={'input_tokens': 100}), record(usage={'output_tokens': 0}),
                         record(role='learn', cache_hit=True, route=[]),
                         record('default', usage={'custom': 8})],
                        routes=True, details=True, markdown=True)
        self.assertIn('2/3 (67%)', report)
        self.assertIn('| 2 | 100 | 0 | 100.0 | 0.0 |', report)
        self.assertIn('learn / unknown / unknown / unknown', report)
        self.assertIn('fixture-model / default', report)
        self.assertIn('"custom": 8', report)
        self.assertIn('| learn (學習筆記) | — | — | 0 | — | 1 |', report)
        zero = render([record(usage={'input_tokens': 0})], markdown=True)
        self.assertIn('| grade (評分) | 0 | — |', zero)

    def test_empty_workspace_and_invalid_flags(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder)/'new'
            result = cli(missing)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('沒有模型呼叫紀錄', result.stdout)
            for args in [('--days', '0'), ('--days', '-1'), ('--days', '1.5'), ('--stage', 'other')]:
                self.assertEqual(cli(missing, *args).returncode, 2)
            self.assertFalse(missing.exists())
