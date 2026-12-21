import csv
import tempfile
import unittest
from pathlib import Path

from scripts.collection.sources import read_csv

FIXTURE = Path(__file__).resolve().parents[1] / 'evals' / 'calibrate-threads-posts.csv'


def write(rows, header):
    handle = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, encoding='utf-8-sig', newline='')
    writer = csv.writer(handle)
    writer.writerow(header)
    writer.writerows(rows)
    handle.close()
    return handle.name


class CsvImportTest(unittest.TestCase):
    def test_synthetic_fixture_reads_five_sources_with_text(self):
        rows = list(read_csv(FIXTURE))
        self.assertEqual(5, len(rows))
        self.assertTrue(all(r['text'] and r['author'] for r in rows))

    def test_chinese_headers_are_read_and_extra_columns_ignored(self):
        path = write([['1', '甲', '2026-12-01 10:00', 'https://www.threads.net/@a/post/X1', '主題', '摘要', '內文', '已讀']],
                     ['序號', '作者', '發文時間（台北）', '原文連結', '主題', '摘要', '收藏頁可見文字', '擷取狀態'])
        row = next(read_csv(path))
        self.assertEqual(('甲', '內文', '已讀'), (row['author'], row['text'], row['coverage']))
        self.assertNotIn('主題', row)

    def test_missing_text_is_marked_as_missing_source(self):
        path = write([['https://www.threads.net/@a/post/X2', 'a', '', '']], ['url', 'author', 'date', 'text'])
        self.assertEqual('待補原文', next(read_csv(path))['coverage'])

    def test_invalid_url_raises(self):
        path = write([['not-a-url', 'a', '', 'x']], ['url', 'author', 'date', 'text'])
        with self.assertRaises(ValueError):
            list(read_csv(path))


if __name__ == '__main__':
    unittest.main()
