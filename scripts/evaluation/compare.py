"""Paired, uncached writer or grader experiments on a versioned public fixture."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

from scripts.models.providers import generate, ProviderFailure, ROOT, stage_instructions
from scripts.models.presets import default_routes
from scripts.models.setup import FIXTURE, check_result, payload_for, validate_route
from scripts.models.usage import Counts, counters, fraction
from scripts.notes.writing import render
from scripts.storage.library import digest, passed

# One source and note in the interface language, with faithful versions and planted errors.
GRADER_FIXTURE = ROOT / 'evals/grader-cases.json'
# Requests sent at the same time.
WORKERS = 4


def grader_draft(fixture, case):
    """The fixture's note with this case's replacements applied everywhere they occur."""
    draft = fixture['draft']
    for old, new in case['replace']:
        if old not in draft:
            raise ValueError(f"Case {case['id']} replaces text that is not in the note.")
        draft = draft.replace(old, new)
    return draft


def run_call(role, payload, route, instructions, fixture, calls):
    receipt, error = {}, None
    try:
        items, receipt = generate(role, payload, {role: route}, instructions)
        check_result(role, items, fixture)
        return items[0]
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        if isinstance(exc, ProviderFailure):
            receipt = exc.receipt
        error = f'{type(exc).__name__}: {exc}'
        return None
    finally:
        calls.append(dict(stage=role, route=route, usage=receipt.get('usage', {}),
                          instruction_sha256=hashlib.sha256(instructions.encode()).hexdigest(),
                          input_digest=digest(payload), error=error))


def grade_case(arm, route, instruction, fixture, case):
    calls = []
    payload = payload_for('grade', fixture)
    payload['topics'][0]['draft'] = grader_draft(fixture, case)
    grade = run_call('grade', payload, route, instruction, fixture, calls)
    record = dict(arm=arm, case=case['id'], calls=calls, rewrites=0, expected_error=case['expected_error'],
                  outcome='graded' if grade else 'grader failed')
    if grade:
        record.update(passed=passed(grade), scores=grade['scores'], fatal=grade['fatal'], issue=grade['issue'])
    return record


def write_case(arm, route, instruction, fixture, max_rewrites):
    """Write the note, grade it with the default grader and rewrite it until it passes or the limit is reached."""
    calls = []
    record = dict(arm=arm, case='original', calls=calls, rewrites=0)
    payload = payload_for('grade', fixture)
    topic = payload['topics'][0]
    writer_input = payload_for('write', fixture)
    topic['materials'] = writer_input['sections'][0]['materials']
    grade = None
    for attempt in range(max_rewrites + 1):
        record['rewrites'] = attempt
        section = run_call('write', writer_input, route, instruction, fixture, calls)
        if not section:
            return dict(record, outcome='writer failed')
        topic['draft'] = render(topic['topic'], topic['materials'], {section['anchor']: section}, language='en')
        record.update(draft_digest=digest(topic['draft']), synthetic_draft=topic['draft'])
        grade = run_call('grade', payload, default_routes()['grade'], stage_instructions('grade'), fixture, calls)
        if not grade or passed(grade):
            break
        writer_input['feedback']['grader'] = grade
    record['outcome'] = 'graded' if grade else 'grader failed'
    if grade:
        record.update(passed=passed(grade), scores=grade['scores'], fatal=grade['fatal'])
    return record


def compare(args):
    if args.candidate_rules and args.baseline != args.candidate:
        raise ValueError('For an instruction comparison, keep both routes identical.')
    for route in [args.baseline, args.candidate]:
        validate_route(args.stage, route)
    path = GRADER_FIXTURE if args.stage == 'grade' else FIXTURE
    fixture = json.loads(path.read_text(encoding='utf-8'))
    stage_input = payload_for(args.stage, fixture)
    rules = {'baseline': stage_instructions(args.stage, stage_input)}
    rules['candidate'] = (stage_instructions(args.stage, stage_input, args.candidate_rules.read_text(encoding='utf-8'))
                          if args.candidate_rules else rules['baseline'])
    jobs = []
    for arm, route in [('baseline', args.baseline), ('candidate', args.candidate)]:
        for _ in range(args.repeat):
            if args.stage == 'grade':
                jobs += [(grade_case, arm, route, rules[arm], fixture, case) for case in fixture['cases']]
            else:
                jobs.append((write_case, arm, route, rules[arm], fixture, args.max_rewrites))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(lambda job: job[0](*job[1:]), jobs))
    return dict(stage=args.stage, fixture=path.stem, labels='synthetic fixture expectations',
                cache='local inference cache bypassed; provider caching may apply', results=results)


def summarize(experiment, accepted):
    for arm in ('baseline', 'candidate'):
        rows = [r for r in experiment['results'] if r['arm'] == arm]
        counts = Counts()
        for row in rows:
            for call in row['calls']:
                counts.record(False, counters(call['route'][0], call['usage']))
        graded = [r for r in rows if 'passed' in r]
        summary = dict(arm=arm, samples=len(rows), graded=len(graded), failures=len(rows)-len(graded),
                       known_tokens=counts.tokens if counts.covered else None,
                       coverage=fraction(counts.covered, counts.calls),
                       pass_rate=fraction(sum(r['passed'] for r in graded), len(graded)),
                       rewrites=sum(r['rewrites'] for r in rows))
        if experiment['stage'] == 'grade':
            # Measure the decision of the rubric's fidelity gate, independent of style.
            missed = alarms = 0
            for row in graded:
                flagged = row['fatal'] or row['scores'][0] < 32
                missed += row['expected_error'] and not flagged
                alarms += not row['expected_error'] and flagged
            spread = {}
            for row in graded:
                spread.setdefault(row['case'], []).append(row['scores'][0])
            summary.update(fidelity=spread, missed_errors=missed, false_alarms=alarms, labels=experiment['labels'],
                           known_tokens_per_attempted_draft=counts.tokens/len(rows) if counts.covered else None)
        else:
            judgments = [accepted.get(r.get('draft_digest')) for r in rows]
            n = judgments.count(True)
            summary.update(human_accepted=n, human_unknown=judgments.count(None),
                           tokens_per_accepted_topic=counts.tokens/n if n and None not in judgments
                           and counts.samples['input']==counts.samples['output']==counts.calls else None)
        print(json.dumps(summary))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='Calls live providers and writes an experiment receipt')
    run.add_argument('stage', choices=['write','grade'])
    run.add_argument('--baseline', nargs=3, required=True)
    run.add_argument('--candidate', nargs=3, required=True)
    run.add_argument('--candidate-rules', type=Path)
    run.add_argument('--max-rewrites', type=int, default=0, choices=range(4))
    run.add_argument('--repeat', type=int, default=1, choices=range(1, 6), help='Send every case this many times')
    run.add_argument('--output', type=Path, required=True)
    show = commands.add_parser('report', help='Summarize a saved experiment offline')
    show.add_argument('receipt', type=Path)
    show.add_argument('--labels', type=Path, help='Apply human error labels offline')
    show.add_argument('--accepted', type=Path, help='JSON object mapping writer draft digests to human approval booleans')
    args = parser.parse_args()
    accepted = {}
    if args.command == 'run':
        if args.output.exists():
            parser.error('Choose a new output path.')
        result = compare(args)
    else:
        result = json.loads(args.receipt.read_text())
        accepted = json.loads(args.accepted.read_text()) if args.accepted else {}
        if not isinstance(accepted, dict) or not all(type(v) is bool for v in accepted.values()):
            parser.error('Expected a map of draft digests to boolean decisions.')
        labels = json.loads(args.labels.read_text()) if args.labels else None
        if labels is not None:
            if result['stage'] != 'grade':
                parser.error('--labels applies to grader comparisons')
            cases = {row['case'] for row in result['results']}
            if not isinstance(labels, dict) or set(labels) != cases or not all(type(v) is bool for v in labels.values()):
                parser.error('Labels must map every case to a boolean error flag: ' + ', '.join(sorted(cases)))
            result['labels'] = 'user-supplied labels'
            for row in result['results']:
                row['expected_error'] = labels[row['case']]
    if args.command == 'run':
        with args.output.open('x') as handle:
            json.dump(result, handle, indent=2)
    summarize(result, accepted)


if __name__ == '__main__':
    main()
