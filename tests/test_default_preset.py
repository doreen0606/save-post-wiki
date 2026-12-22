import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.models import presets, setup
from scripts.storage.library import Library


class DefaultPresetTests(unittest.TestCase):
    def test_free_beta_is_the_only_default(self):
        self.assertEqual(presets.default_routes(), presets.load_presets()['beta']['routes'])
        with self.assertRaises(ValueError):
            presets.default_routes({'a': {'routes': {}}, 'b': {'routes': {}}})

    def test_new_workspace_uses_the_default_combination(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(Path(folder))
            self.addCleanup(lib.db.close)
            self.assertEqual(lib.routes, presets.default_routes())

    def test_saved_workspace_routes_win_over_the_default(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'routes.json').write_text(
                '{"classify": ["claude", "m", "low"], "write": ["claude", "m", "low"],'
                ' "synthesize": ["claude", "m", "low"], "grade": ["claude", "m", "low"]}')
            lib = Library(Path(folder))
            self.addCleanup(lib.db.close)
            self.assertEqual(lib.routes['grade'], ['claude', 'm', 'low'])

    def test_describe_names_the_matching_combination_or_custom(self):
        claude = dict(presets.load_presets()['claude']['routes'])
        self.assertEqual(presets.describe(claude), 'Claude 組合')
        self.assertEqual(presets.describe(dict(claude, grade=['claude', 'claude-opus-5-5', 'high'])), '已自訂')

    def test_stage_menu_title_shows_the_current_combination(self):
        routes = presets.default_routes()
        with patch.object(setup.menu, 'select', return_value=None) as select:
            setup.pick_routes(routes)
        self.assertEqual(select.call_args.args[0], '選擇要變更的階段（目前：Free Beta 組合）')

    def test_model_suggestions_come_from_the_combinations(self):
        self.assertIn('gemini-helium-high', setup.suggested_models('agy'))

    def test_first_setup_names_what_keeping_means(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(Path(folder))
            self.addCleanup(lib.db.close)
            with patch.object(setup.menu, 'select', return_value=setup.KEEP) as select:
                setup.offer_preset(lib)
        options = dict(select.call_args.args[1])
        self.assertEqual(options[setup.KEEP], '沿用目前設定（Free Beta 組合）')
        self.assertTrue(options['beta'].startswith('Free Beta（預設）'))


if __name__ == '__main__':
    unittest.main()
