import argparse
import unittest

from scripts.models import setup
from scripts.notes.intents import INTENTS, parse_intent
from scripts.notes.writing import render
from scripts.storage.library import ROOT, check_classification


def reply(intent):
    return [dict(id='a', anchor='a', topic='T', intent=intent, reason='r', evidence='text')]


class IntentTests(unittest.TestCase):
    def test_four_intents_are_accepted_and_others_rejected(self):
        self.assertEqual(INTENTS, ('學習', '靈感', '工具', '資源'))
        for intent in INTENTS:
            check_classification(reply(intent), [dict(id='a', text='text')], {})
        with self.assertRaises(ValueError):
            check_classification(reply('觀點'), [dict(id='a', text='text')], {})

    def test_classifier_instructions_define_each_intent(self):
        rules = (ROOT/'skills/classify-saved-post/SKILL.md').read_text()
        for intent in INTENTS:
            self.assertIn(f'- {intent}：', rules)

    def test_english_note_translates_new_intents(self):
        entries = [dict(source=dict(id=i, url='https://example.org', author='w', text='t', date='', coverage='c'),
                        classification=dict(id=i, anchor=i, intent=intent, topic='T'))
                   for i, intent in (('a', '工具'), ('b', '資源'))]
        sections = {i: dict(heading='h' + i, summary='s', points=['p'], tags=['x'], tools=[], feedback='f')
                    for i in 'ab'}
        note = render('T', entries, sections, 'o', 'en')
        self.assertIn('"Tool"', note)
        self.assertIn('"Resource"', note)

    def test_decide_accepts_the_new_intents_on_the_command_line(self):
        for intent, english in zip(INTENTS, ('learning', 'Inspiration', 'tool', 'RESOURCE')):
            self.assertEqual(parse_intent(intent), intent)
            self.assertEqual(parse_intent(english), intent)
        with self.assertRaises(argparse.ArgumentTypeError):
            parse_intent('觀點')
