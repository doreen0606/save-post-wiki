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


def quotes(grade: dict) -> list[dict] | None:
    """The source and quote pairs of a grade, or None for one saved by an earlier version in another format."""
    evidence = grade.get('evidence')
    well_formed = isinstance(evidence, list) and all(
        isinstance(item, dict) and isinstance(item.get('source'), str) and isinstance(item.get('quote'), str)
        for item in evidence)
    return evidence if well_formed else None


def missing_quotes(grade: dict) -> int:
    return sum(item.get('found') is False for item in quotes(grade) or [])


def trusted_grade(grade: dict | None) -> dict | None:
    """The grade as feedback for the writing stages, without quotes that were not found."""
    if not grade or quotes(grade) is None:
        return grade
    return dict(grade, evidence=[{key: value for key, value in item.items() if key != 'found'}
                                 for item in quotes(grade) if item.get('found') is not False])


def quote_lines(grade: dict) -> list[str]:
    """The evidence as Markdown lines; an earlier format is shown as it was saved."""
    pairs = quotes(grade)
    if pairs is None:
        evidence = grade.get('evidence')
        return [f'- {item}' for item in evidence] if isinstance(evidence, list) else [str(evidence)]
    return ['- ' + tr('「{quote}」（{source}）', quote=' '.join(item['quote'].split()), source=item['source'])
            + (tr('：找不到這段引文') if item.get('found') is False else '') for item in pairs]
