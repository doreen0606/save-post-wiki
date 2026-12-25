import csv
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from scripts.i18n import tr
from scripts.progress import progress
from scripts.ui import live


def read_csv(path, platform='threads', account='local'):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        # Line 1 is the header, so data rows start at line 2.
        for line, row in enumerate(csv.DictReader(f), 2):
            url = (row.get('原文連結') or row.get('url') or '').strip()
            raw = row.get('收藏頁可見文字') or row.get('text') or ''
            parts = urlsplit(url)
            if parts.scheme not in ('http','https') or not parts.hostname:
                raise ValueError(tr('CSV 第 {line} 列沒有有效的原文連結（需要 http 或 https 網址）：{0}。修正這一列後再執行一次。', url or tr('（空白）'), line=line))
            native = parts.path.strip('/').split('/')[-1] or hashlib.sha256(url.encode()).hexdigest()
            yield {'id': f'{platform}:{account}:{native}', 'author': row.get('作者') or row.get('author',''),
                   'url': url, 'text': raw, 'date': row.get('發文時間（台北）') or row.get('date',''),
                   'coverage': row.get('擷取狀態') or ('使用者提供的文字' if raw else '待補原文'),
                   'example': False}

def x_pages(token, account, fetch=None):
    from urllib.request import Request, urlopen
    from urllib.parse import urlencode, quote
    if not fetch:
        def fetch(url):
            with urlopen(Request(url,headers={'Authorization':'Bearer '+token}),timeout=30) as resp:
                return json.load(resp)
    cursor=None
    while True:
        params={'max_results':100,'tweet.fields':'author_id,created_at,note_tweet','expansions':'author_id'}
        if cursor: params['pagination_token']=cursor
        data=fetch('https://api.x.com/2/users/'+quote(account,safe='')+'/bookmarks?'+urlencode(params))
        if data.get('errors'): raise ValueError(tr('X 回傳的收藏不完整。已讀到的貼文都已保存，稍後再執行一次 spw sync --platform x。'))
        authors={a['id']:a['username'] for a in data.get('includes',{}).get('users',[])}
        rows=[]
        for post in data.get('data',[]):
            native=post['id']
            rows.append({'id':f'x:{account}:{native}','author':authors.get(post.get('author_id'),''),'url':'https://x.com/i/status/'+native,
                         'text':post.get('note_tweet',{}).get('text') or post['text'],'date':post.get('created_at',''),
                         'coverage':'書籤 API 貼文','example':False})
        cursor=data.get('meta',{}).get('next_token')
        yield rows, 'complete' if not cursor else None
        if not cursor: return


CARD_JS = """() => Array.from(document.querySelectorAll('[data-pressable-container]'))
.filter(el=>!el.parentElement.closest('[data-pressable-container]')).map(el=>{
 const links=[...el.querySelectorAll('a[href*="/post/"]')];
 const a=links.find(x=>x.querySelector('time')) || links[0];
 const m=a?.pathname.match(/^\\/@([^/]+)\\/post\\/([\\w-]+)\\/?$/);
 return m && {native:m[2],author:m[1],url:a.origin+a.pathname,text:el.innerText,date:a.querySelector('time')?.dateTime||''};
}).filter(Boolean)"""
SCROLL_JS="""() => {let el=document.querySelector('[data-pressable-container]')?.parentElement;
while(el && !(el.scrollHeight>el.clientHeight+10 && /auto|scroll/.test(getComputedStyle(el).overflowY))) el=el.parentElement;
el=el||document.scrollingElement; el.scrollBy(0,Math.max(300,el.clientHeight*.85)); return el.scrollTop+el.clientHeight>=el.scrollHeight-3;}"""

def open_browser(pw, profile):
    """Open the persistent Chromium profile, turning the common launch failures into instructions."""
    from playwright.sync_api import Error
    try:
        return pw.chromium.launch_persistent_context(str(profile), headless=False)
    except Error as exc:
        message = str(exc)
        if "Executable doesn't exist" in message:
            raise RuntimeError(tr('找不到這個版本 Playwright 需要的 Chromium。請執行 playwright install chromium，再重新執行 spw sync。')) from None
        if 'ProcessSingleton' in message or 'already in use' in message:
            raise RuntimeError(tr('專用瀏覽器已經開著。請關閉 SavePostWiki 開啟的 Chromium 視窗後再試。')) from None
        raise


SAVED_URL = 'https://www.threads.com/saved'
CARD_SELECTOR = '[data-pressable-container]'
CARD_WAIT_MS = 15000


def on_saved_page(page):
    url = urlsplit(page.url)
    return url.hostname in ('www.threads.com', 'threads.com') and url.path.rstrip('/') == '/saved'


def wait_for_saved_page(page, ask=input):
    """Wait until the reader is signed in and the saved page is open; sign-in usually lands elsewhere."""
    prompt = tr('? 請在專用瀏覽器登入 Threads，完成後按 Enter（輸入 q 離開）：')
    while True:
        if ask(prompt).strip().lower() == 'q':
            raise ValueError(tr('已取消同步，沒有讀取任何收藏。'))
        if not on_saved_page(page):
            progress.info(tr('→ 前往 Threads 收藏頁'))
            page.goto(SAVED_URL, wait_until='domcontentloaded')
        if not on_saved_page(page):
            prompt = tr('? 還沒進到收藏頁，看起來尚未登入。請在瀏覽器登入後按 Enter（輸入 q 離開）：')
            continue
        try:
            page.wait_for_selector(CARD_SELECTOR, timeout=CARD_WAIT_MS)
        except Exception:
            pass  # An empty collection has no cards; the reader loop reports it.
        return


def threads_pages(profile, account, known=(), limit=None):
    import re
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        progress.info(tr('→ 開啟 Threads 收藏頁'))
        ctx=open_browser(pw,profile)
        try:
            page=ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(SAVED_URL,wait_until='domcontentloaded')
            wait_for_saved_page(page)
            seen=set(); stable=0; fetched=0
            for _ in range(12000):
                cards=page.evaluate(CARD_JS)
                if not cards: raise ValueError(tr('收藏頁上找不到任何貼文。請確認登入的帳戶有收藏，或 Threads 的版面是否改變。'))
                rows=[]
                for c in cards:
                    native=c['native']
                    if native in seen: continue
                    seen.add(native)
                    sid=f'threads:{account}:{native}'
                    raw=c['text']; coverage='收藏頁可見文字'; retry=False
                    if sid not in known:
                        if limit and fetched>=limit: break
                        fetched+=1
                        live.start('scan', tr('讀取第 {fetched} 則新收藏的原文與作者回覆', fetched=fetched))
                        detail=ctx.new_page()
                        try:
                            from scripts.collection.thread_detail import read_detail, numbered_coverage
                            chain=read_detail(detail,c)
                            replies=[x for x in chain if x['native']!=native]
                            if replies:
                                raw='\n\n'.join([next((x['text'] for x in chain if x['native']==native),c['text'])]+[x['text']+'\n'+x['url'] for x in replies])
                                coverage='已讀原文頁可見同作者回覆；完整度未確認'
                            total,positions=numbered_coverage(c,chain)
                            if total:
                                retry=len(positions)!=total
                                coverage=f'已讀編號串文 {len(positions)}/{total}'
                        except Exception as err:
                            retry=True
                            coverage='部分擷取，續文讀取失敗'
                        finally: detail.close()
                    rows.append({'id':sid,'author':c['author'],'url':c['url'],'text':raw,'date':c['date'],'coverage':coverage,'retry_detail':retry,'example':False})
                bottom=page.evaluate(SCROLL_JS)
                stable=stable+1 if bottom and not rows else 0
                if limit and fetched>=limit:
                    yield rows,'limit'
                    return
                yield rows,'visible-bottom' if stable>=5 else None
                if stable>=5: return
                page.wait_for_timeout(1500 if bottom else 350)
            raise RuntimeError(tr('收藏太多，這次沒有讀到底。已讀到的貼文都已保存，再執行一次 spw sync 會從上次停下的地方之後繼續。'))
        finally: ctx.close()

def numbered_chain(root,cards):
    """Accept consecutive, explicitly numbered same-author cards on the root detail page."""
    import re
    result=[]; expected=1
    for c in cards:
        if not result and c['native']!=root['native']: continue
        if c['author']!=root['author']: continue
        if not re.search(r'(?:^|\n)\s*'+str(expected)+r'\s*/(?:\s*\d+)?\s*(?:$|\n)',c['text']): break
        result.append(c); expected+=1
    return result
