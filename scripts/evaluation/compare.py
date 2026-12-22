"""Paired, uncached writer or grader experiments on a versioned public fixture."""
import argparse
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

CASES = ('original', 'changed-badge')


def run_call(role, payload, route, instructions, fixture, calls):
    receipt = {}
    try:
        items, receipt = generate(role, payload, {role: route}, instructions)
        check_result(role, items, fixture)
        return items[0]
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        if isinstance(exc, ProviderFailure):
            receipt = exc.receipt
        return None
    finally:
        calls.append(dict(stage=role, route=route, usage=receipt.get('usage', {}),
                          instruction_sha256=hashlib.sha256(instructions.encode()).hexdigest(),
                          input_digest=digest(payload)))


def compare(args):
    fixture = json.loads(FIXTURE.read_text())
    stage_input = payload_for(args.stage, fixture)
    rules = stage_instructions(args.stage, stage_input)
    grade_rules = stage_instructions('grade')
    if args.candidate_rules and args.baseline != args.candidate:
        raise ValueError('For an instruction comparison, keep both routes identical.')
    for route in [args.baseline, args.candidate]:
        validate_route(args.stage, route)
    grader = default_routes()['grade']
    labels = {'original': False, 'changed-badge': True}
    provenance = 'synthetic fixture expectations'
    results = []
    for arm, route in [('baseline', args.baseline), ('candidate', args.candidate)]:
        instruction = (stage_instructions(args.stage, stage_input, args.candidate_rules.read_text())
                       if arm == 'candidate' and args.candidate_rules else rules)
        for case in CASES if args.stage == 'grade' else ['original']:
            calls = []
            payload = payload_for('grade', fixture)
            topic = payload['topics'][0]
            record = dict(arm=arm, case=case, calls=calls, rewrites=0)
            results.append(record)
            if args.stage == 'grade':
                if case == 'changed-badge':
                    topic['draft'] = topic['draft'].replace('blue badge', 'red badge')
                record['expected_error'] = labels[case]
                grade = run_call('grade', payload, route, instruction, fixture, calls)
            else:
                writer_input = payload_for(args.stage, fixture)
                topic['materials'] = writer_input['sections'][0]['materials']
                grade = None
                for attempt in range(args.max_rewrites + 1):
                    record['rewrites'] = attempt
                    section = run_call(args.stage, writer_input, route, instruction, fixture, calls)
                    if not section:
                        record['outcome'] = 'writer failed'
                        break
                    topic['draft'] = render(topic['topic'], topic['materials'], {section['anchor']: section}, language='en')
                    record['draft_digest'] = digest(topic['draft'])
                    record['synthetic_draft'] = topic['draft']
                    grade = run_call('grade', payload, grader, grade_rules, fixture, calls)
                    if not grade or passed(grade):
                        break
                    writer_input['feedback']['grader'] = grade
                if record.get('outcome') == 'writer failed':
                    continue
            record['outcome'] = 'graded' if grade else 'grader failed'
            if grade:
                record.update(passed=passed(grade), scores=grade['scores'], fatal=grade['fatal'])
    return dict(stage=args.stage, fixture=FIXTURE.stem, labels=provenance,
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
            summary.update(missed_errors=missed, false_alarms=alarms, labels=experiment['labels'],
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
    run.add_argument('--labels', type=Path, help='Human error labels for the two frozen grader cases')
    run.add_argument('--output', type=Path, required=True)
    show = commands.add_parser('report', help='Summarize a saved experiment offline')
    show.add_argument('receipt', type=Path)
    show.add_argument('--labels', type=Path, help='Apply human error labels offline')
    show.add_argument('--accepted', type=Path, help='JSON object mapping writer draft digests to human approval booleans')
    args = parser.parse_args()
    labels = None
    if args.labels:
        labels = json.loads(args.labels.read_text())
        if not isinstance(labels, dict) or set(labels) != set(CASES) or not all(type(v) is bool for v in labels.values()):
            parser.error('Labels must map original and changed-badge to boolean error flags.')
    accepted = {}
    if args.command == 'run':
        if labels and args.stage != 'grade':
            parser.error('--labels applies to grader comparisons')
        if args.output.exists():
            parser.error('Choose a new output path.')
        result = compare(args)
    else:
        result = json.loads(args.receipt.read_text())
        accepted = json.loads(args.accepted.read_text()) if args.accepted else {}
        if not isinstance(accepted, dict) or not all(type(v) is bool for v in accepted.values()):
            parser.error('Expected a map of draft digests to boolean decisions.')
    if labels:
        if result['stage'] != 'grade':
            parser.error('--labels applies to grader comparisons')
        result['labels'] = 'user-supplied labels'
        for row in result['results']:
            row['expected_error'] = labels[row['case']]
    if args.command == 'run':
        with args.output.open('x') as handle:
            json.dump(result, handle, indent=2)
    summarize(result, accepted)


if __name__ == '__main__':
    main()
