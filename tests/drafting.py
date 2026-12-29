"""A workspace and a scripted model for tests that draft, grade and rewrite notes."""
from __future__ import annotations

import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from scripts.notes.writing import make_preview
from scripts.storage.library import Library

PASS = [33, 22, 18, 13, 4]
FAIL = [28, 22, 18, 13, 4]


def grade_reply(topic: str, scores: list[int], issue: str = 'ok', evidence: object = ()) -> list[dict]:
    return [dict(topic=topic, scores=scores, fatal=False, issue=issue, evidence=list(evidence))]


class DraftingTestCase(unittest.TestCase):
    """Each topic in `topics` holds one confirmed post whose ID and text are the topic name."""
    topics: tuple[str, ...] = ('Alpha',)

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = Library(self.root / 'workspace')
        self.addCleanup(self.lib.db.close)
        self.lib.add([self.post(t) for t in self.topics])
        self.classify()
        for topic in self.topics:
            self.lib.decide(topic)
        self.requests: list[tuple[str, dict]] = []
        self.scores: dict[str, list[int]] = {}
        self.issue = 'The opening credits ann with a claim the post does not make.'
        self.evidence: list[dict] = []
        self.version = 0

    @staticmethod
    def post(id: str, text: str | None = None) -> dict:
        return dict(id=id, text=text or id, author='ann', url='https://example.com/' + id, coverage='full',
                    date='2026-01-01', example=False)

    def classify(self) -> None:
        pending = [s['id'] for s, decision, _ in self.lib.rows() if not decision]
        self.lib.classify([dict(id=t, anchor=t, topic=t, intent='學習', reason='r', evidence=t) for t in pending])

    def reply(self, role: str, payload: dict, *_: object) -> tuple[list[dict], dict]:
        self.requests.append((role, payload))
        if role == 'write':
            items = [dict(anchor=s['anchor'], heading='H', summary=f'summary {self.version}', points=['p'], tags=['t'],
                          tools=[], feedback='f') for s in payload['sections']]
        elif role == 'synthesize':
            items = [dict(overview=f'overview {self.version}', display_title=payload['topic'])]
        else:
            topic = payload['topics'][0]['topic']
            items = grade_reply(topic, self.scores.get(topic, PASS), self.issue, self.evidence)
        return items, {'usage': {}}

    def draft(self, model: Callable | None = None, **options: object) -> dict:
        """Run make_preview with the scripted model; each run writes different text."""
        self.version += 1
        self.requests.clear()
        with patch('scripts.storage.library.generate', side_effect=model or self.reply):
            return make_preview(self.lib, **options)

    def sent(self, role: str) -> dict:
        return next(payload for name, payload in self.requests if name == role)
