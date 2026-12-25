"""Collect the author's opening replies and pinned replies from a permalink conversation."""
import re
from scripts.collection.sources import CARD_JS, SCROLL_JS

# Do not collect recommended posts below the conversation.
DETAIL_JS = CARD_JS.replace('return m &&', """const boundary=[...document.querySelectorAll('h1,h2,h3,[role=heading]')].find(h=>/^(more from threads|related threads|suggested posts|推薦貼文|更多來自 Threads 的內容)$/i.test(h.innerText.trim()));
 if(boundary && boundary.compareDocumentPosition(el)&Node.DOCUMENT_POSITION_FOLLOWING) return null;
 return m &&""")

PINNED=('pinned','已置頂','置頂')

def conversation(root,cards):
    """Return same-author cards and whether another author's reply was reached.

    After that reply, keep only pinned cards and parts of the root's numbered thread.
    """
    author=root['author'].casefold()
    natives=[c['native'] for c in cards]
    start=natives.index(root['native']) if root['native'] in natives else 0
    total,_=numbered_coverage(root,cards)
    found={}; ended=False
    for position,card in enumerate(cards):
        pinned=any(line.strip().casefold() in PINNED for line in card['text'].splitlines())
        if card['author'].casefold()!=author:
            ended=ended or (position>start and not pinned)
        elif pinned or not ended or any(int(m[2])==total for m in _POSITION.finditer(card['text'])):
            found.setdefault(card['native'],card)
    return list(found.values()),ended

def read_detail(page,root):
    page.goto(root['url'],wait_until='domcontentloaded',timeout=20000)
    page.locator('[data-pressable-container]').first.wait_for(timeout=8000)
    replies={}; stable=0
    for attempt in range(40):
        before=len(replies)
        found,ended=conversation(root,page.evaluate(DETAIL_JS))
        for r in found:
            previous=replies.get(r['native'])
            if previous is None or len(r['text'])>len(previous['text']):
                replies[r['native']]=r
        # A numbered thread with missing parts keeps scrolling past other authors.
        bottom=page.evaluate(SCROLL_JS)
        stable=stable+1 if bottom and len(replies)==before else 0
        total,positions=numbered_coverage(root,replies.values())
        if total and len(positions)==total: break
        if total is None and (ended or stable>=5 and attempt>=10): break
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
