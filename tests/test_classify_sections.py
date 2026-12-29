"""The classifier sees every existing section, so it never has to guess which topics exist."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.storage.library import Library


def post(id: str, text: str, **extra: object) -> dict:
    return dict(id=id, text=text, author='ann', url='https://example.com/' + id, coverage='full', date='', example=False, **extra)


def decision(id: str, topic: str, anchor: str | None = None) -> dict:
    return dict(id=id, anchor=anchor or id, topic=topic, intent='學習', reason='r', evidence='text')


class ClassifySectionsTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name))
        self.addCleanup(self.lib.db.close)

    def request(self) -> dict:
        """Classify the pending posts and return the payload the model received."""
        def reply(role, payload, *_):
            return [decision(s['id'], 'New') for s in payload['sources']], {'usage': {}}
        with patch('scripts.storage.library.generate', side_effect=reply) as call:
            self.lib.classify()
        return call.call_args.args[1]

    def test_every_section_is_offered_even_when_its_title_shares_no_characters(self) -> None:
        topics = [f'Topic {n}' for n in range(12)]
        self.lib.add([post(f'p{n}', 'text') for n in range(12)])
        self.lib.classify([decision(f'p{n}', topic) for n, topic in enumerate(topics)])
        self.lib.add([post('new', 'text 完全不同的內容')])
        existing = self.request()['existing']
        self.assertEqual([s['topic'] for s in existing], topics)
        self.assertEqual(existing[0], {'topic': 'Topic 0', 'anchor': 'p0', 'intent': '學習'})

    def test_posts_that_share_a_section_list_it_once(self) -> None:
        self.lib.add([post('a', 'text'), post('b', 'text')])
        self.lib.classify([decision('a', 'T'), decision('b', 'T', anchor='a')])
        self.lib.add([post('c', 'text')])
        self.assertEqual([s['anchor'] for s in self.request()['existing']], ['a'])

    def test_calibration_examples_are_not_offered_as_sections(self) -> None:
        self.lib.add([post('training:a', 'text', training=True), post('b', 'text')])
        self.lib.classify([decision('training:a', 'Private')], training=True)
        self.assertEqual(self.request()['existing'], [])


if __name__ == '__main__':
    unittest.main()
