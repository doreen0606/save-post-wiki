"""Run a single stateless model turn in an empty working directory."""
import json
import subprocess
import tempfile
from pathlib import Path
from scripts.notes.intents import INTENTS, TEMPLATES
from scripts.progress import model_wait
from scripts.models.telemetry import parse_receipt

ROOT = Path(__file__).resolve().parents[2]
RULES = {"classify": "skills/classify-saved-post/SKILL.md", "write": "skills/write-topic-note/SKILL.md",
         "synthesize": "skills/write-topic-note/synthesis.md", "grade": "evals/rubric.md"}


def section_intents(payload):
    return {material['classification']['intent']
            for section in payload.get('sections', []) for material in section.get('materials', [])}


# A maintainer note at the top of each instruction file; it never reaches the model, the cache key or draft signatures.
PIPELINE_NOTE = '> **Pipeline:** '


def without_pipeline_note(text):
    lines = text.split('\n')
    kept = [line for line in lines if not line.startswith(PIPELINE_NOTE)]
    if len(kept) == len(lines):
        return text
    # Drop the blank line that separated the note from the instructions.
    index = next(i for i, line in enumerate(lines) if line.startswith(PIPELINE_NOTE))
    if index < len(kept) and kept[index] == '':
        del kept[index]
    return '\n'.join(kept)


def read_instructions(path):
    return without_pipeline_note((ROOT / path).read_text())


def stage_instructions(role, payload=None, base=None):
    """Stage instructions; the writer also gets the guidance for each intent in its sections (all without a payload)."""
    text = read_instructions(RULES[role]) if base is None else without_pipeline_note(base)
    if role != 'write':
        return text
    wanted = INTENTS if payload is None else [i for i in INTENTS if i in section_intents(payload)]
    return '\n\n'.join([text, *(read_instructions(TEMPLATES[i]) for i in wanted)])


class ProviderFailure(RuntimeError):
    def __init__(self, message, receipt, raw=None):
        super().__init__(message)
        self.receipt=receipt
        # The model's text, kept so a failed reply can be inspected.
        self.raw=raw


def reply_items(raw):
    """The items array of a reply; a lone array under another key, such as an echoed "sections", also counts."""
    reply = json.loads(raw)
    if isinstance(reply, dict) and isinstance(reply.get('items'), list):
        return reply['items']
    lists = [v for v in reply.values() if isinstance(v, list)] if isinstance(reply, dict) else []
    if len(reply) == 1 and len(lists) == 1:
        return lists[0]
    raise KeyError('items')


def claude_reply(stdout):
    try:
        reply = json.loads(stdout)
    except ValueError:
        return {}
    return reply if isinstance(reply, dict) else {}


def generate(role, payload, routes, instructions=None):
    provider, model, effort = routes[role]
    if instructions is None:
        instructions = stage_instructions(role, payload)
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
        elif provider == 'claude':
            cmd = ['claude', '-p', '--output-format', 'json', '--model', model, '--tools', '', '--safe-mode',
                   '--strict-mcp-config', '--no-session-persistence']
            if effort != 'default':
                cmd += ['--effort', effort]
        else:
            raise ValueError('Unknown provider: ' + provider)
        try:
            with model_wait(role, model, payload):
                result = subprocess.run(cmd, cwd=tmp, input=prompt if provider in ('codex', 'claude') else None,
                                        capture_output=True, text=True, timeout=420)
        except FileNotFoundError as exc:
            raise ProviderFailure(f'Install the {provider} CLI and retry.', {}) from exc
        try:
            receipt=parse_receipt(provider,result.stdout)
        except ValueError:
            receipt={'request_id':None,'usage':{},'reported_model':None}
        reply = claude_reply(result.stdout) if provider == 'claude' else {}
        if result.returncode or reply.get('is_error'):
            # Claude's envelope carries metadata, so match hints against its message only.
            diagnostic = (result.stderr + str(reply.get('result') or result.stdout)).lower()
            message = f'{provider} exited with status {result.returncode}. Check the provider CLI and retry.'
            for terms, hint in [
                (('not logged in', 'unauthorized', 'authentication required'), 'Sign in to the provider CLI and retry.'),
                (('permission denied', 'access denied', 'forbidden'), 'Check account access to the requested model.'),
                (('invalid effort', 'unsupported effort', 'reasoning effort is not supported'), 'Select a supported effort.'),
                (('model not found', 'unknown model', 'unsupported model', 'model is not supported'), 'Edit the model identifier and retry.'),
                (('quota', 'rate limit'), 'Check provider quota and retry later.'),
                (('connection refused', 'network error'), 'Check the connection and retry.'),
            ]:
                if any(term in diagnostic for term in terms):
                    message = hint
                    break
            raise ProviderFailure(message, receipt)
        try:
            if provider == 'codex':
                raw = output.read_text()
            else:
                raw = json.loads(result.stdout)['result' if provider == 'claude' else 'response']
            raw = raw.strip()
        except (KeyError, ValueError, TypeError, AttributeError, OSError) as exc:
            raise ProviderFailure('Provider returned an unreadable response.', receipt, result.stdout) from exc
        if raw.startswith('```'):
            raw = raw.split('\n',1)[1].rsplit('```',1)[0]
        try:
            return reply_items(raw), receipt
        except (KeyError,ValueError,TypeError,AttributeError) as exc:
            raise ProviderFailure('Provider returned an invalid items array.',receipt,raw) from exc
