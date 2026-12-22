import contextlib
import io
import unittest

from scripts.models import verify_report as report

CLAUDE_USAGE = {'input_tokens': 2, 'cache_creation_input_tokens': 2477,
                'cache_read_input_tokens': 649, 'output_tokens': 643}


def entry(stage='write', route=('claude', 'claude-sonnet-5-5', 'medium'), **extra):
    return dict(dict(stage=stage, route=list(route), status='passed', seconds=9.6,
                     reported_model=route[1]), **extra)


def printed(function, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = function(*args)
    return out.getvalue(), result


class VerifyReportTests(unittest.TestCase):
    def test_claude_tokens_include_cached_input(self):
        line = report.outcome(entry(usage=CLAUDE_USAGE))
        self.assertEqual(line, '✓ 10s  3.1k → 643 tokens')

    def test_grade_shows_total_out_of_one_hundred(self):
        line = report.outcome(entry('grade', scores=[34, 22, 11, 9, 3], fatal=False))
        self.assertIn('範例草稿 79/100', line)
        self.assertNotIn('fatal', line)

    def test_failure_names_reason_and_runnable_fix(self):
        failed = entry('grade', ('codex', 'gpt-6.2-astra', 'medium'), status='failed',
                       error='Edit the model identifier and retry.')
        text, _ = printed(report.stage_result, '[5/5] 評分  ', failed, False)
        self.assertIn('✗ 10s · 帳號無法使用此模型', text)
        self.assertIn('→ 換一個模型：spw models set grade codex <模型 ID> <effort>', text)

    def test_missing_cli_suggests_install_and_retry(self):
        reason, fix = report.failure(entry(status='failed', error='Install the agy CLI and retry.',
                                           route=('agy', 'gemini-helium-medium', 'default')))
        self.assertEqual(reason, '找不到 agy CLI')
        self.assertIn('spw models test write', fix)

    def test_columns_align_across_stages(self):
        routes = {'classify': ['codex', 'gpt-6-luna', 'medium'],
                  'grade': ['claude', 'claude-opus-5-6', 'medium']}
        line = report.StageLine(routes, ['classify', 'grade'])
        first = line.prefix(1, 'classify', routes['classify'])
        second = line.prefix(2, 'grade', routes['grade'])
        self.assertEqual(report.width(first), report.width(second))

    def test_summary_says_whether_settings_changed(self):
        text, _ = printed(report.summary, [entry()], 44.2, False)
        self.assertIn('全部通過（1/1，共 44 秒）。目前設定可以使用，未做任何變更。', text)
        text, _ = printed(report.summary, [entry()], 44.2, True)
        self.assertIn('已儲存新設定', text)

    def test_summary_notes_providers_that_hide_the_model(self):
        hidden = entry(route=('agy', 'gemini-helium-medium', 'default'), reported_model=None)
        text, _ = printed(report.summary, [hidden], 9, False)
        self.assertIn('註：agy 不回報實際使用的模型', text)

    def test_failed_summary_returns_count_for_the_error(self):
        _, message = printed(report.summary, [entry(), entry(status='failed', error='x')], 9, False)
        self.assertEqual(message, '1/2 通過，設定未變更。')

    def test_verbose_prints_audit_details(self):
        text, _ = printed(report.stage_result, '', entry(input_digest='abc', usage=CLAUDE_USAGE), True)
        self.assertIn('"input_digest": "abc"', text)

    def test_waiting_is_silent_without_a_terminal(self):
        err = io.StringIO()
        report.progress.setLevel(report.logging.INFO)
        self.addCleanup(report.progress.setLevel, report.logging.NOTSET)
        with contextlib.redirect_stderr(err), report.waiting('[1/1] '):
            self.assertFalse(report.progress.isEnabledFor(report.logging.INFO))
        self.assertEqual(err.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
