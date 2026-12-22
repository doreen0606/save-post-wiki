import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.models.providers import stage_instructions
from scripts.notes.writing import draft_sections
from scripts.storage import library
from scripts.storage.library import Library, migrate_routes


def material(anchor, intent):
    return {'source': {'id': anchor, 'text': 'text'}, 'classification': {'anchor': anchor, 'intent': intent}}


def section_reply(payload):
    return [dict(anchor=s['anchor'], heading='H', summary='S', feedback='F', points=['P'], tools=[], tags=['t'])
            for s in payload['sections']], {'usage': {}}


class WriteInstructionTests(unittest.TestCase):
    def test_writer_gets_guidance_only_for_intents_in_the_request(self):
        payload = {'sections': [{'materials': [material('a', '工具')]}, {'materials': [material('b', '靈感')]}]}
        text = stage_instructions('write', payload)
        self.assertIn('## Intent 工具', text)
        self.assertIn('## Intent 靈感', text)
        self.assertNotIn('## Intent 學習', text)
        self.assertLess(text.index('## Intent 靈感'), text.index('## Intent 工具'))

    def test_without_a_payload_every_intent_is_included(self):
        text = stage_instructions('write')
        for intent in ('學習', '靈感', '工具', '資源'):
            self.assertIn(f'## Intent {intent}', text)

    def test_other_stages_are_unchanged(self):
        self.assertNotIn('## Intent', stage_instructions('grade'))


class MigrateRoutesTests(unittest.TestCase):
    def setUp(self):
        library._warned.clear()

    def migrate(self, routes):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            merged = migrate_routes(routes)
        return merged, err.getvalue()

    def test_learn_becomes_write_and_inspire_is_dropped(self):
        old = {'classify': ['c', 'm', 'e'], 'learn': ['codex', 'sol', 'default'],
               'inspire': ['agy', 'gemini', 'medium'], 'grade': ['g', 'm', 'e']}
        merged, warning = self.migrate(old)
        self.assertEqual(merged, {'classify': ['c', 'm', 'e'], 'grade': ['g', 'm', 'e'],
                                  'write': ['codex', 'sol', 'default'], 'synthesize': ['codex', 'sol', 'default']})
        self.assertIn('原 inspire 的 agy · gemini · medium 不再使用', warning)
        self.assertIn('inspire', old)

    def test_same_routes_merge_silently_and_warn_once(self):
        _, warning = self.migrate({'learn': ['a', 'b', 'c'], 'inspire': ['a', 'b', 'c']})
        self.assertEqual(warning, '')
        self.migrate({'learn': ['a', 'b', 'c'], 'inspire': ['x', 'y', 'z']})
        _, again = self.migrate({'learn': ['a', 'b', 'c'], 'inspire': ['x', 'y', 'z']})
        self.assertEqual(again, '')

    def test_current_routes_are_returned_as_a_copy(self):
        current = {'write': ['a', 'b', 'c']}
        merged, _ = self.migrate(current)
        self.assertEqual(merged, current)
        self.assertIsNot(merged, current)


class DraftSectionsTests(unittest.TestCase):
    def test_mixed_intents_in_a_topic_share_one_write_request(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(Path(folder))
            self.addCleanup(lib.db.close)
            with patch('scripts.storage.library.generate', side_effect=lambda role, payload, *a: section_reply(payload)) as call:
                written = draft_sections(lib, {'T': [material('a', '學習'), material('b', '靈感')]})
        self.assertEqual(set(written), {'a', 'b'})
        self.assertEqual([c.args[0] for c in call.call_args_list], ['write'])


if __name__ == '__main__':
    unittest.main()
