import unittest

import cli
from scripts.models.errors import StageFailure, explain, stage_failure
from scripts.models.providers import reply_items

ROUTE = ['claude', 'claude-sonnet-5-5', 'medium']


class ReplyItemsTests(unittest.TestCase):
    def test_items_key_is_read(self):
        self.assertEqual(reply_items('{"items": [1]}'), [1])

    def test_a_lone_list_under_another_key_is_read(self):
        self.assertEqual(reply_items('{"sections": [{"anchor": "a"}]}'), [{'anchor': 'a'}])

    def test_ambiguous_or_missing_lists_are_rejected(self):
        for raw in ('{"a": [1], "b": [2]}', '[1, 2]', '{"x": 1}', '{"sections": [1], "note": "x"}'):
            with self.subTest(raw=raw), self.assertRaises(KeyError):
                reply_items(raw)


class StageFailureTests(unittest.TestCase):
    def test_invalid_reply_names_stage_subject_reason_and_fix(self):
        message = str(stage_failure('write', ROUTE, '主題「T」', 'Provider returned an invalid items array.', '/w/r.txt'))
        self.assertIn('寫筆記失敗（主題「T」）：模型的回應不是要求的 JSON 格式。', message)
        self.assertIn('通常重試就會成功', message)
        self.assertIn('spw models set write claude <模型 ID> <effort>', message)
        self.assertIn('模型的原始回應已存到：/w/r.txt', message)
        self.assertNotIn('Provider returned', message)

    def test_unknown_errors_still_say_what_to_do(self):
        reason, fix = explain('grade', ROUTE, 'something odd')
        self.assertEqual(reason, 'claude 執行失敗')
        self.assertIn('重新執行', fix)

    def test_sync_failure_says_how_to_continue_without_collecting_again(self):
        with self.assertRaises(StageFailure) as caught, cli.resumable('sync'):
            raise stage_failure('write', ROUTE, '主題「T」', 'Provider returned an invalid items array.')
        self.assertIn('執行 spw rewrite', str(caught.exception))
        self.assertIn('不會重新抓取收藏', str(caught.exception))

    def test_the_hint_is_added_once(self):
        with self.assertRaises(StageFailure) as caught, cli.resumable('sync'), cli.resumable('sync'):
            raise stage_failure('write', ROUTE, 'x', 'timed out')
        self.assertEqual(str(caught.exception).count('spw rewrite'), 1)


if __name__ == '__main__':
    unittest.main()
