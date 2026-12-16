import unittest
from scripts.collection.thread_detail import conversation
from scripts.notes.note_tags import normalize_tag
from scripts.models.telemetry import parse_receipt

class TechnicalTests(unittest.TestCase):
    def test_same_author_pinned_and_unnumbered(self):
        def card(id,author,text):
            return dict(native=id,author=author,text=text)
        root=card('r','alice','root')
        cards=[card('p','alice','Pinned\nprerequisite'),root,card('t','alice','transport'),root,card('z','alice','2 / 4\ncontinued'),card('x','bob','Author\nno'),card('late','alice','Author\nreply to bob')]
        found,ended=conversation(root,cards)
        self.assertEqual([c['native'] for c in found],['p','r','t','z'])
        self.assertTrue(ended)
    def test_tags(self):
        for before,after in [('Google Maps','Google-Maps'),('#AI 代理/工具','AI-代理/工具'),('12','主題-12'),('##',''),('AI　設計','AI-設計')]:
            self.assertEqual(normalize_tag(before),after)
    def test_receipts(self):
        data='{"type":"thread.started","thread_id":"t"}\n{"type":"turn.completed","usage":{"input_tokens":20,"cached_input_tokens":8,"output_tokens":3}}'
        r=parse_receipt('codex',data)
        self.assertEqual(r['usage']['input_tokens'],20)
        self.assertEqual(r['request_id'],'t')
        self.assertEqual(parse_receipt('agy','{"response":"ok"}')['usage'],{})
    def test_normalized_names_are_valid(self):
        import re
        tags=['AI 前端設計','Google Maps','###來源','AI　工具／元件','123','Agent.lifecycle','多代理/運作狀態']
        for original in tags:
            tag=normalize_tag(original)
            self.assertRegex(tag,r'^[\w-]+(?:/[\w-]+)*$')
            self.assertFalse(tag.isdecimal())

    def test_delayed_numbered_thread_does_not_stop_at_visible_bottom(self):
        from unittest.mock import Mock
        from scripts.collection.thread_detail import DETAIL_JS, read_detail, numbered_coverage
        def card(n):
            return {'native':str(n),'text':f'正文\n{n}\n/\n11','author':'owner','url':f'https://example.org/{n}'}
        root=card(1)
        frames=iter([[root]]*12+[[card(i) for i in range(1,12)]])
        page=Mock()
        page.evaluate.side_effect=lambda js: next(frames) if js==DETAIL_JS else True
        results=read_detail(page,root)
        self.assertEqual(numbered_coverage(root,results),(11,set(range(1,12))))
        self.assertEqual(page.wait_for_timeout.call_count,12)

    def test_missing_middle_is_partial_even_with_last_segment(self):
        from scripts.collection.thread_detail import numbered_coverage
        cards=[dict(native=str(i),text=f'part\n{i}/3') for i in (1,3,3)]
        self.assertEqual(numbered_coverage(cards[0],cards),(3,{1,3}))
