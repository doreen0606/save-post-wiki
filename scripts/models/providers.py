"""Run a single stateless model turn in an empty working directory."""
import json
import subprocess
import tempfile
from pathlib import Path
from scripts.progress import model_wait
from scripts.models.telemetry import parse_receipt

ROOT = Path(__file__).resolve().parents[2]
RULES = {"classify": "skills/classify-saved-post/SKILL.md",
         "learn": "skills/write-topic-note/SKILL.md",
         "inspire": "skills/write-topic-note/SKILL.md", "grade": "evals/rubric.md", "synthesize": "skills/write-topic-note/synthesis.md"}


class ProviderFailure(RuntimeError):
    def __init__(self, message, receipt):
        super().__init__(message)
        self.receipt=receipt

def generate(role, payload, routes, instructions=None):
    provider, model, effort = routes[role]
    if instructions is None:
        instructions = (ROOT / RULES[role]).read_text()
    prompt = instructions + '\nNo tools. Return only a JSON object with a single items array.\n' + json.dumps(payload, ensure_ascii=False)
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / 'response.json'
        if provider == 'codex':
            cmd = ['codex', 'exec', '--json', '--ephemeral', '--skip-git-repo-check', '--ignore-user-config',
                   '-s', 'read-only', '-m', model, '-o', str(output)]
            if effort != 'default':
                cmd += ['-c', 'model_reasoning_effort="' + effort + '"']
            cmd += ['-']
        elif provider == 'agy':
            cmd = ['agy', '--sandbox', '--mode', 'plan', '--disable-slash-commands', '--model', model,
                   '-p', prompt, '--output-format', 'json']
            if effort != 'default':
                cmd += ['--effort', effort]
        else:
            raise ValueError('Unknown provider: ' + provider)
        with model_wait(role, model, payload):
            result = subprocess.run(cmd, cwd=tmp, input=prompt if provider=='codex' else None,
                                    capture_output=True, text=True, timeout=420)
        try:
            receipt=parse_receipt(provider,result.stdout)
        except ValueError:
            receipt={'request_id':None,'usage':{},'reported_model':None}
        if result.returncode:
            diagnostic = (result.stderr + result.stdout).lower()
            message = f'{provider} exited with status {result.returncode}. Check the provider CLI and retry.'
            for terms, hint in [
                (('not logged in', 'unauthorized', 'authentication required'), 'Sign in to the provider CLI and retry.'),
                (('permission denied', 'access denied', 'forbidden'), 'Check account access to the requested model.'),
                (('invalid effort', 'unsupported effort', 'reasoning effort is not supported'), 'Select a supported effort.'),
                (('model not found', 'unknown model', 'unsupported model'), 'Edit the model identifier and retry.'),
                (('quota', 'rate limit'), 'Check provider quota and retry later.'),
                (('connection refused', 'network error'), 'Check the connection and retry.'),
            ]:
                if any(term in diagnostic for term in terms):
                    message = hint
                    break
            raise ProviderFailure(message, receipt)
        raw = output.read_text() if provider == 'codex' else json.loads(result.stdout)['response']
        raw = raw.strip()
        if raw.startswith('```'):
            raw = raw.split('\n',1)[1].rsplit('```',1)[0]
        try:
            return json.loads(raw)['items'], receipt
        except (KeyError,ValueError) as exc:
            raise ProviderFailure('Provider returned an invalid items array.',receipt) from exc
