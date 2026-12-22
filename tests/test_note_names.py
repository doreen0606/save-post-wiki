"""A note's file name is its title; titles that would share a file are one topic."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.notes.writing import groups
from scripts.storage.library import Library, check_classification, clean_name, encode


def item(id, topic, anchor=None):
    return dict(id=id, anchor=anchor or id, topic=topic, intent='學習', reason='r', evidence='text')


class CleanNameTests(unittest.TestCase):
    def test_the_file_name_is_the_title_without_a_suffix(self):
        self.assertEqual(clean_name('Code review 流程'), 'Code review 流程')

    def test_rejected_characters_and_extra_spaces_become_one_space(self):
        self.assertEqual(clean_name('A/B:  C?'), 'A B C')

    def test_long_titles_fit_the_file_name_limit(self):
        name = clean_name('品' * 120)
        self.assertLessEqual(len((name + '.md').encode()), 255)
        self.assertTrue(name.startswith('品'))


class SameTopicTests(unittest.TestCase):
    def test_classifier_titles_that_share_a_file_join_the_existing_topic(self):
        pending = [dict(id='b', text='text'), dict(id='c', text='text')]
        decided = {'a': item('a', 'Code Review')}
        checked = check_classification([item('b', 'code review'), item('c', 'Code/Review', 'b')], pending, decided)
        self.assertEqual([i['topic'] for i in checked], ['Code Review', 'Code Review'])

    def test_a_reader_title_that_shares_a_file_joins_that_topic(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(Path(folder))
            self.addCleanup(lib.db.close)
            with lib.db:
                for id, topic in (('a', 'Code Review'), ('b', 'Other')):
                    lib.db.execute('insert into source values (?,?,?,?,0)',
                                   (id, encode(dict(id=id, text='text', example=False)), encode(item(id, topic)), encode(item(id, topic))))
            lib.decide('b', topic='code review')
            self.assertEqual({d['topic'] for _, d, _ in lib.rows()}, {'Code Review'})

    def test_stored_titles_that_clash_are_reported_before_writing(self):
        rows = [(dict(id='a', example=False), item('a', 'Topic'), 1), (dict(id='b', example=False), item('b', 'topic'), 1)]
        with patch('scripts.notes.writing.attach', side_effect=lambda s: s), self.assertRaises(ValueError) as caught:
            groups(type('Lib', (), {'rows': lambda self: rows})())
        self.assertIn('Topic、topic', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
