import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.models.runs import workflow, prompt_metadata
from scripts.models.usage import workspace_report
from scripts.storage.library import Library
from scripts.notes.writing import make_preview
from cli import publish


def provider(role, payload, routes, instructions):
    if role == 'write':
        items = [dict(anchor=s['anchor'], heading='Title', summary='Summary', feedback='OK',
                      points=['Point'], tools=[], tags=['one']) for s in payload['sections']]
    elif role == 'synthesize':
        items = [dict(overview='Overview')]
    else:
        items = [dict(topic=payload['topics'][0]['topic'], scores=[35,25,20,15,5], fatal=False, issue='OK', evidence='source')]
    return items, dict(usage={'input_tokens': 10, 'output_tokens': 2})


class RunsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lib = Library(self.root/'workspace')
        self.addCleanup(self.lib.db.close)

    def report(self):
        return workspace_report(self.lib.path, 7, None, True, True)

    def test_parallel_topics_reuse_feedback_and_acceptance(self):
        lib = self.lib
        decisions = []
        for topic in ['First', 'Second']:
            lib.add([dict(id=topic, text='private-test-string', author='example', url='#',
                          coverage='example', date='', example=False)])
            decisions.append(dict(id=topic, anchor=topic, topic=topic, intent='學習',
                                  reason='classification', evidence='private'))
        lib.classify(incoming=decisions)
        for d in decisions:
            lib.decide(d['id'])
        with patch('scripts.storage.library.generate', side_effect=provider):
            with workflow(lib, 'rewrite'):
                first = make_preview(lib)
            publish(lib, self.root/'vault')
            report = self.report()
            self.assertEqual(report, self.report())
            self.assertIn('已發布', report)
            self.assertIn('已知 tokens 72', report)
            self.assertNotIn('private-test-string', report)
            calls = [json.loads(raw) for raw, in lib.db.execute("select data from audit where kind='model_call'")]
            self.assertEqual(len({r['run_id'] for r in calls}), 1)
            self.assertTrue(all(first['versions'][r['topic']] == r['version'] for r in calls))
            self.assertEqual(len(set(first['versions'].values())), 2)
            with workflow(lib, 'rewrite'):
                make_preview(lib)
            self.assertIn('整份草稿重用 2', self.report())
            with lib.db:
                lib.put('one_time_feedback', {'First': ['private-feedback']})
            with workflow(lib, 'rewrite'):
                make_preview(lib)
            report = self.report()
            self.assertIn('reader feedback', report)
            self.assertIn('整份草稿重用 1', report)
            # The comment changes the write and synthesize requests; the unchanged draft reuses its grade.
            self.assertIn('1/3 (33%)', report)
            self.assertNotIn('private-feedback', report)

    def test_legacy_interrupted_and_unfinished(self):
        lib = self.lib
        self.assertIn('舊紀錄', self.report())
        with self.assertRaises(KeyboardInterrupt), workflow(lib, 'sync'):
            raise KeyboardInterrupt()
        self.assertIn('interrupted', self.report())
        with lib.db:
            lib.audit('run_start', dict(run_id='crash', utc='then', command='rewrite'))
        self.assertIn('未寫入結束紀錄', self.report())

    def test_failed_call_keeps_context_without_diagnostics(self):
        lib = self.lib
        with patch('scripts.storage.library.generate', side_effect=RuntimeError('secret-api-key')):
            with self.assertRaises(RuntimeError), workflow(lib, 'sync'):
                lib.infer('classify', {'sources': [{'id': 'one', 'text': 'private-post'}]})
        report = self.report()
        self.assertIn('failed', report)
        self.assertIn('shared batch', report)
        self.assertNotIn('secret-api-key', report)
        self.assertNotIn('private-post', report)
        self.assertIn('回報 0/1', report)

    def test_instruction_identity_and_disjoint_sizes(self):
        meta = prompt_metadata('skill.md', 'rules', {'sources':[{'text':'abc','references':[{'text':'xx'}]}],
                                                    'feedback':'check','draft':'note'})
        self.assertEqual(meta['chars'], dict(instructions=5, materials=3, references=2, feedback=5, draft=4))
        self.assertNotEqual(meta['instruction_sha256'], prompt_metadata('skill.md','rules2',{})['instruction_sha256'])
