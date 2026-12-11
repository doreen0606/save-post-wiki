import unittest
from unittest.mock import patch

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright=None

from scripts.collection.sources import CARD_JS, SCROLL_JS

@unittest.skipIf(sync_playwright is None,'Install Playwright for the local browser fixture')
class BrowserFixture(unittest.TestCase):
    def test_visible_cards_and_scroll(self):
        markup='<base href="https://www.threads.com/"><main style="height:160px;overflow:auto">'
        for n in range(6):
            markup+=f'<article data-pressable-container style="height:120px"><a href="/@owner/post/id{n}"><time datetime="2026-12-01">Dec 1</time></a>正文{n}<span data-pressable-container>引用</span></article>'
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page(); page.set_content(markup+'</main>')
                rows=page.evaluate(CARD_JS)
                self.assertEqual([r['native'] for r in rows],[f'id{i}' for i in range(6)])
                self.assertEqual(rows[0]['date'],'2026-12-01')
                self.assertTrue(rows[0]['url'].startswith('https://www.threads.com/@owner/post/'))
                page.evaluate(SCROLL_JS)
                self.assertGreater(page.locator('main').evaluate('el=>el.scrollTop'),0)
            finally: browser.close()

    def test_permalink_waits_for_unbadged_numbered_replies(self):
        from scripts.collection.thread_detail import read_detail, numbered_coverage
        def card(i):
            return f'<article data-pressable-container><a href="/@writer/post/p{i}"><time>today</time></a><p>Body {i}</p><div>{i}/11</div></article>'
        import json
        html=card(1)+'<script>setTimeout(()=>document.body.insertAdjacentHTML("beforeend",'+json.dumps(''.join(card(i) for i in range(2,12)))+'),3200)</script>'
        root=dict(native='p1',author='writer',url='https://fixture.test/@writer/post/p1',text='Body 1\n1/11')
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page()
                page.route('https://fixture.test/**',lambda route: route.fulfill(body=html,content_type='text/html'))
                cards=read_detail(page,root)
                self.assertEqual(numbered_coverage(root,cards),(11,set(range(1,12))))
            finally: browser.close()
