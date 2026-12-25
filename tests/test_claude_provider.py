import json
import subprocess
import unittest
from unittest.mock import patch

from scripts.models import providers, setup
from scripts.models.telemetry import parse_receipt
from scripts.models.usage import counters

ROUTES = {'write': ['claude', 'claude-sonnet-5-5', 'low']}


def reply(**changes):
    body = dict(type='result', is_error=False, session_id='s1', result='```json\n{"items":[1]}\n```',
                usage=dict(input_tokens=2, cache_creation_input_tokens=100, cache_read_input_tokens=20,
                           output_tokens=10, output_tokens_details=dict(thinking_tokens=4)),
                modelUsage={'claude-sonnet-5-5': {}})
    return json.dumps(dict(body, **changes))


class ClaudeProviderTests(unittest.TestCase):
    def call(self, stdout, code=0, routes=ROUTES):
        done = subprocess.CompletedProcess([], code, stdout, '')
        with patch.object(providers.subprocess, 'run', return_value=done) as run:
            return providers.generate('write', {}, routes, 'rules'), run

    def test_command_is_isolated_and_prompt_uses_stdin(self):
        (items, receipt), run = self.call(reply())
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], ['claude', '-p'])
        for flag in ('--safe-mode', '--strict-mcp-config', '--no-session-persistence'):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index('--tools') + 1], '')
        self.assertEqual(cmd[cmd.index('--effort') + 1], 'low')
        self.assertIn('rules', run.call_args.kwargs['input'])
        self.assertEqual(items, [1])
        self.assertEqual((receipt['request_id'], receipt['reported_model']), ('s1', 'claude-sonnet-5-5'))

    def test_default_effort_is_omitted(self):
        _, run = self.call(reply(), routes={'write': ['claude', 'claude-sonnet-5-5', 'default']})
        self.assertNotIn('--effort', run.call_args.args[0])

    def test_error_reply_fails_with_hint_and_keeps_receipt(self):
        for code in (0, 1):
            with self.assertRaises(providers.ProviderFailure) as caught:
                self.call(reply(is_error=True, result='Not logged in'), code)
            self.assertIn('Sign in', str(caught.exception))
            self.assertEqual(caught.exception.receipt['request_id'], 's1')

    def test_several_models_leave_reported_model_unknown(self):
        receipt = parse_receipt('claude', reply(modelUsage={'a': {}, 'b': {}}))
        self.assertIsNone(receipt['reported_model'])

    def test_input_counter_includes_cache(self):
        usage = parse_receipt('claude', reply())['usage']
        self.assertEqual(counters('claude', usage), dict(input=122, output=10, cached=20, reasoning=4))
        self.assertEqual(counters('claude', {}), {})

    def test_effort_validation(self):
        setup.validate_route('write', ['claude', 'claude-sonnet-5-5', 'max'])
        with self.assertRaises(ValueError):
            setup.validate_route('write', ['claude', 'claude-sonnet-5-5', 'none'])
