import json
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.models.providers import stage_instructions
from scripts.notes.writing import draft_sections
from scripts.storage import library
from scripts.storage.library import Library
from scripts.models.presets import default_routes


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


class SavedRoutesTests(unittest.TestCase):
    def test_routes_for_other_stages_are_rejected_with_a_way_out(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'routes.json').write_text(json.dumps({'classify': ['c', 'm', 'e'], 'learn': ['c', 'm', 'e']}))
            with self.assertRaises(ValueError) as caught:
                Library(Path(folder))
        self.assertIn('刪除這個檔案會改用預設的 Free Beta 組合', str(caught.exception))

    def test_a_missing_file_uses_the_default_combination(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(Path(folder))
            self.addCleanup(lib.db.close)
            self.assertEqual(lib.routes, default_routes())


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
