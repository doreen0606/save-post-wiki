"""Attach dated technical references to material, and look up the quotes a grade relies on."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.i18n import tr
from scripts.storage.library import source_span

# The name a grade uses when it quotes the note itself rather than a source.
DRAFT = 'draft'


def attach(source):
    result=dict(source)
    refs={r['url']:r for r in source.get('references',[])}
    for entry in json.loads((Path(__file__).resolve().parents[2]/'references.json').read_text()):
        if any(term.casefold() in source['text'].casefold() for term in entry['terms']):
            for ref in entry['references']:
                refs.setdefault(ref['url'],ref)
    if refs:
        result['references']=list(refs.values())
    return result


def quotable(materials: list[dict], draft: str) -> dict[str, str]:
    """The text behind each name a grade may cite: the draft, a source ID or a reference URL."""
    texts = {DRAFT: draft}
    for source in (material['source'] for material in materials):
        texts[source['id']] = '\n'.join(str(source.get(key) or '') for key in ('text', 'author', 'date', 'coverage', 'url'))
        texts.update({ref['url']: ref.get('finding', '') for ref in source.get('references', [])})
    return texts


def check_quotes(grade: dict, materials: list[dict], draft: str) -> dict:
    """The grade with `found` on each quote: whether the cited text contains it, apart from whitespace."""
    texts = quotable(materials, draft)
    return dict(grade, evidence=[dict(item, found=source_span(item['quote'], texts.get(item['source'], '')) is not None)
                                 for item in grade['evidence']])


def missing_quotes(grade: dict) -> int:
    evidence = grade.get('evidence')
    return sum(item.get('found') is False for item in evidence) if isinstance(evidence, list) else 0


def trusted_grade(grade: dict | None) -> dict | None:
    """The grade as feedback for the writing stages, without quotes that were not found."""
    if not grade or not isinstance(grade.get('evidence'), list):
        return grade
    return dict(grade, evidence=[{key: value for key, value in item.items() if key != 'found'}
                                 for item in grade['evidence'] if item.get('found') is not False])


def quote_lines(grade: dict) -> list[str]:
    """The evidence as Markdown lines; grades saved by earlier versions hold plain text."""
    evidence = grade.get('evidence')
    if not isinstance(evidence, list):
        return [str(evidence)]
    return ['- ' + tr('「{quote}」（{source}）', quote=' '.join(item['quote'].split()), source=item['source'])
            + (tr('：找不到這段引文') if item.get('found') is False else '') for item in evidence]
