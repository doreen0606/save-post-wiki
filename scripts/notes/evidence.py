"""Attach narrowly scoped, dated technical references to material sent to a writer."""
import json
from pathlib import Path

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
