"""Collect same-author messages in a permalink conversation, including unnumbered replies."""
import re
from scripts.collection.sources import CARD_JS, SCROLL_JS

# Do not collect recommended posts below the conversation.
DETAIL_JS = CARD_JS.replace('return m &&', """const boundary=[...document.querySelectorAll('h1,h2,h3,[role=heading]')].find(h=>/^(more from threads|related threads|suggested posts|推薦貼文|更多來自 Threads 的內容)$/i.test(h.innerText.trim()));
 if(boundary && boundary.compareDocumentPosition(el)&Node.DOCUMENT_POSITION_FOLLOWING) return null;
 return m &&""")

def conversation(root,cards):
    seen=set()
    for card in cards:
        if card['author'].casefold()!=root['author'].casefold() or card['native'] in seen:
            continue
        numbered=bool(re.search(r'(?:^|\n)\s*\d+\s*/\s*\d*\s*(?:\n|$)',card['text']))
        if card['native']!=root['native'] and not numbered and not any(line.strip().casefold() in ('author','作者','串文作者','發文者','pinned','已置頂','置頂') for line in card['text'].splitlines()):
            continue
        seen.add(card['native'])
        yield card

def read_detail(page,root):
    page.goto(root['url'],wait_until='domcontentloaded',timeout=20000)
    page.locator('[data-pressable-container]').first.wait_for(timeout=8000)
    replies={}; stable=0
    for attempt in range(40):
        before=len(replies)
        for r in conversation(root,page.evaluate(DETAIL_JS)):
            previous=replies.get(r['native'])
            if previous is None or len(r['text'])>len(previous['text']):
                replies[r['native']]=r
        bottom=page.evaluate(SCROLL_JS)
        stable=stable+1 if bottom and len(replies)==before else 0
        total,positions=numbered_coverage(root,replies.values())
        if total and len(positions)==total: break
        if total is None and stable>=5 and attempt>=10: break
        page.wait_for_timeout(700)
    return list(replies.values())

_POSITION=re.compile(r'(?:^|\n)[ \t]*(\d+)[ \t]*\n?[ \t]*/[ \t]*\n?[ \t]*(\d+)[ \t]*(?=\n|$)')

def numbered_coverage(root, cards):
    """Derive the denominator only from the root, then verify each distinct ordinal."""
    primary=next((c for c in cards if c['native']==root['native']),root)
    match=_POSITION.search(primary.get('text',''))
    if not match: return None, set()
    total=int(match[2])
    positions={int(m[1]) for c in cards for m in _POSITION.finditer(c['text'])
               if int(m[2])==total and 1<=int(m[1])<=total}
    return total,positions
