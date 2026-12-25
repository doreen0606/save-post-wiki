import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ui
from scripts.screens import home, workspace_rows


class BoxTests(unittest.TestCase):
    def test_rows_line_up_and_long_values_wrap_inside(self):
        shown = ui.box('同步完成', [('新增收藏', '4 則'), ('驗收頁', '很長的路徑' * 12)], 40, color=False)
        self.assertEqual({ui.width(line) for line in shown.splitlines()}, {40})
        self.assertIn('新增收藏  4 則', shown)

    def test_narrow_terminals_keep_a_usable_width(self):
        with patch('shutil.get_terminal_size', return_value=__import__('os').terminal_size((2, 10))):
            shown = ui.box('T', [('a', 'b')], color=False)
        self.assertEqual(ui.width(shown.splitlines()[0]), ui.BOX_MIN_WIDTH)


class PromptTests(unittest.TestCase):
    def test_enter_returns_the_default_and_says_so(self):
        out = io.StringIO()
        with patch('builtins.input', return_value=''), contextlib.redirect_stdout(out):
            self.assertEqual(ui.ask('工作區', '~/.save-post-wiki'), '~/.save-post-wiki')
        self.assertIn('直接按 Enter 使用：~/.save-post-wiki', out.getvalue())

    def test_colored_prompts_hide_escape_codes_from_line_editing(self):
        with patch('scripts.ui.colored', return_value=True):
            self.assertEqual(ui.prompt_paint('› ', 'cyan'), '\001\033[36m\002› \001\033[0m\002')
        with patch('scripts.ui.colored', return_value=False):
            self.assertEqual(ui.prompt_paint('› ', 'cyan'), '› ')

    def test_line_editing_is_turned_on_where_readline_exists(self):
        self.assertTrue(ui.enable_line_editing())
        with patch.dict('sys.modules', {'readline': None}):
            self.assertFalse(ui.enable_line_editing())

    def test_clip_marks_the_cut(self):
        self.assertEqual(ui.clip('我把團隊的流程改成', 9), '我把團隊…')
        self.assertEqual(ui.clip('short', 9), 'short')


class LiveTests(unittest.TestCase):
    def test_nothing_is_animated_without_a_terminal(self):
        err = io.StringIO()
        live = ui.Live(err)
        live.start('a', '寫筆記')
        live.print('✓ done')
        live.stop('a')
        self.assertEqual(err.getvalue(), '✓ done\n')


class HomeTests(unittest.TestCase):
    def test_overview_shows_the_next_step_and_grouped_commands(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(out):
            home({'sync': '收集收藏並產生草稿'}, Path(folder), 'sync')
        text = out.getvalue()
        self.assertIn('收藏    還沒有', text)
        self.assertIn('下一步  spw sync  收集收藏並產生草稿', text)
        self.assertIn('日常  sync', text)

    def test_status_without_a_database_reads_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(workspace_rows(Path(folder))[1], ('收藏', '還沒有'))


if __name__ == '__main__':
    unittest.main()
