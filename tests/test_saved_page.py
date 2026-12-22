"""Sync waits for sign-in and opens the saved page itself."""
import unittest
from unittest.mock import patch

from scripts.collection import sources


class FakePage:
    def __init__(self, url, signed_in):
        self.url, self.signed_in, self.visits = url, signed_in, []

    def goto(self, url, wait_until=None):
        self.visits.append(url)
        self.url = url if self.signed_in() else 'https://www.threads.com/login?next=/saved'

    def wait_for_selector(self, selector, timeout=None):
        return True


def answers(*typed):
    replies = iter(typed)
    return lambda prompt: next(replies)


class WaitForSavedPageTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(sources.progress, 'info')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_after_sign_in_lands_on_home_it_opens_the_saved_page(self):
        page = FakePage('https://www.threads.com/', signed_in=lambda: True)
        sources.wait_for_saved_page(page, answers(''))
        self.assertEqual(page.url, sources.SAVED_URL)

    def test_keeps_waiting_until_signed_in(self):
        state = {'signed_in': False}
        prompts = []

        def ask(prompt):
            prompts.append(prompt)
            state['signed_in'] = len(prompts) == 2
            return ''

        page = FakePage('https://www.threads.com/login', signed_in=lambda: state['signed_in'])
        sources.wait_for_saved_page(page, ask)
        self.assertEqual(page.url, sources.SAVED_URL)
        self.assertIn('尚未登入', prompts[1])

    def test_q_cancels_without_reading(self):
        page = FakePage('https://www.threads.com/login', signed_in=lambda: False)
        with self.assertRaises(ValueError) as caught:
            sources.wait_for_saved_page(page, answers('q'))
        self.assertIn('已取消同步', str(caught.exception))
        self.assertEqual(page.visits, [])

    def test_already_on_the_saved_page_goes_straight_on(self):
        page = FakePage(sources.SAVED_URL + '/', signed_in=lambda: True)
        sources.wait_for_saved_page(page, answers(''))
        self.assertEqual(page.visits, [])


if __name__ == '__main__':
    unittest.main()
