"""Compare the grader's pass or fail with the reader's own judgment of the same drafts."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.storage.location import default_workspace
from scripts.storage.library import clean_name, digest, passed

FIELDS = ('note', 'draft', 'draft_digest', 'acceptable', 'reason')
ANSWERS = {'y': True, 'yes': True, 'n': False, 'no': False}

# A spreadsheet runs a cell that starts with one of these as a formula; titles come from other people's posts.
FORMULA_STARTS = ('=', '+', '-', '@', '\t', '\r')


def as_cell(topic: str) -> str:
    return "'" + topic if topic.startswith(FORMULA_STARTS) else topic


def read_preview(workspace: Path) -> dict:
    """The saved drafts and grades, read without changing or locking the workspace."""
    database = workspace.expanduser() / 'library.sqlite'
    if not database.is_file():
        raise ValueError(f'No workspace at {workspace}.')
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as con:
        row = con.execute("select value from settings where key='preview'").fetchone()
    if not row:
        raise ValueError('This workspace has no drafts yet. Run spw sync first.')
    return json.loads(row[0])


def export(workspace: Path, output: Path) -> int:
    """Write one row per draft without its grade, so the reader judges before seeing it."""
    preview = read_preview(workspace)
    review = workspace.expanduser().resolve() / 'review'
    with output.open('x', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        for topic, draft in preview['drafts'].items():
            writer.writerow(dict(note=as_cell(topic), draft=review / (clean_name(topic) + '.md'), draft_digest=digest(draft),
                                 acceptable='', reason=''))
    return len(preview['drafts'])


def agreement(workspace: Path, labels: Path) -> dict:
    """Count agreement and name the notes on which the grader and the reader differ."""
    preview = read_preview(workspace)
    topics = {as_cell(topic): topic for topic in preview['drafts']}
    result: dict = dict(compared=0, agreed=0, grader_too_lenient=[], grader_too_strict=[], unlabelled=[], changed=[])
    with labels.open(newline='', encoding='utf-8-sig') as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        topic, answer = topics.get(row['note'], row['note']), (row['acceptable'] or '').strip().casefold()
        if not answer:
            result['unlabelled'].append(topic)
            continue
        if answer not in ANSWERS:
            raise ValueError(f'"{topic}": acceptable must be y or n, not "{answer}".')
        draft, grade = preview['drafts'].get(topic), preview['grades'].get(topic)
        if draft is None or grade is None or digest(draft) != row['draft_digest']:
            result['changed'].append(topic)
            continue
        result['compared'] += 1
        if passed(grade) == ANSWERS[answer]:
            result['agreed'] += 1
        else:
            result['grader_too_lenient' if passed(grade) else 'grader_too_strict'].append(topic)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name, text in (('export', 'Write a CSV of drafts to judge, without their grades'),
                       ('report', 'Compare the filled-in CSV with the grades')):
        command = commands.add_parser(name, help=text)
        command.add_argument('labels', type=Path, help='The CSV file')
        command.add_argument('--workspace', type=Path, default=default_workspace(),
                             help='The workspace to read (default: the one spw uses)')
    args = parser.parse_args()
    try:
        if args.command == 'export':
            count = export(args.workspace, args.labels)
            print(f'{count} drafts listed in {args.labels}. Read each draft next to its posts, then enter y or n under '
                  'acceptable. Do not open the dashboard first: it shows the grades.')
        else:
            print(json.dumps(agreement(args.workspace, args.labels), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
