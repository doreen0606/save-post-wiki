"""Chromium launch failures explain what to run instead of printing a traceback."""
import unittest
from unittest.mock import MagicMock

from scripts.collection.sources import open_browser

try:
    from playwright.sync_api import Error
except ImportError:  # Playwright is optional for the offline suite.
    Error = None


@unittest.skipIf(Error is None, 'Playwright is not installed')
class OpenBrowserTests(unittest.TestCase):
    def launch_failing_with(self, message):
        pw = MagicMock()
        pw.chromium.launch_persistent_context.side_effect = Error(message)
        with self.assertRaises(RuntimeError) as caught:
            open_browser(pw, '/tmp/profile')
        return str(caught.exception)

    def test_missing_browser_names_the_install_command(self):
        message = self.launch_failing_with("BrowserType.launch_persistent_context: Executable doesn't exist at /x")
        self.assertIn('playwright install chromium', message)

    def test_profile_in_use_asks_to_close_the_window(self):
        self.assertIn('關閉', self.launch_failing_with('Failed to create a ProcessSingleton for your profile directory'))

    def test_other_errors_pass_through(self):
        pw = MagicMock()
        pw.chromium.launch_persistent_context.side_effect = Error('something else')
        with self.assertRaises(Error):
            open_browser(pw, '/tmp/profile')


if __name__ == '__main__':
    unittest.main()
