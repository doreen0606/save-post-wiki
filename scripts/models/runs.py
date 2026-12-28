"""Attribute workflow activity without retaining prompt or draft text."""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import time
from uuid import uuid4


def utc():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def workflow(lib, command):
    if command not in ('calibrate', 'sync', 'rewrite'):
        yield
        return
    lib.trace = dict(run_id=uuid4().hex, trigger=command)
    start = time.monotonic()
    with lib.db:
        lib.audit('run_start', dict(lib.trace, command=command, utc=utc()))
    outcome = 'completed'
    try:
        yield
    except BaseException as exc:
        outcome = 'interrupted' if isinstance(exc, (KeyboardInterrupt, SystemExit)) else 'failed'
        raise
    finally:
        with lib.db:
            lib.audit('run_end', dict(lib.trace, outcome=outcome, elapsed=round(time.monotonic()-start, 3)))
        lib.trace = {}


def prompt_metadata(path, instructions, payload):
    sizes = Counter(instructions=len(instructions))
    categories = {'sources': 'materials', 'source': 'materials', 'references': 'references',
                  'confirmed_examples': 'examples', 'draft': 'draft', 'previous': 'previous', 'sections': 'sections',
                  'materials': 'materials', 'feedback': 'feedback', 'preferences': 'preferences'}
    def count(obj, group):
        if isinstance(obj, dict):
            for key, value in obj.items():
                count(value, categories.get(key, group))
        elif isinstance(obj, list):
            for value in obj:
                count(value, group)
        elif isinstance(obj, str):
            sizes[group] += len(obj)
    count(payload, 'other')
    return dict(instruction=path, instruction_sha256=hashlib.sha256(instructions.encode()).hexdigest(),
                chars=dict(sizes))
