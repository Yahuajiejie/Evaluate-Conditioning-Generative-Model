import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import download as d


class TestDownload(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.meta = dict(url='https://primary.invalid/toy', bytes=3,
                         md5=hashlib.md5(b'toy', usedforsecurity=False).hexdigest())
        for target in ('sys.stdout', 'sys.stderr'):
            redirect = patch(target, new_callable=io.StringIO)
            redirect.start()
            self.addCleanup(redirect.stop)

    def test_catalog(self):
        for slug, item in d.sources().items():
            for name, meta in item['files'].items():
                self.assertEqual(Path(name).name, name)
                self.assertTrue((meta.get('url') or meta['manual_url']).startswith('https://'))
                if 'url' in meta:
                    self.assertGreater(meta['bytes'], 0)
                for algo, length in [('sha256',64),('md5',32)]:
                    if algo in meta:
                        self.assertEqual(len(meta[algo]),length)

    @patch('download.subprocess.run')
    def test_fallback_resume_and_cache(self, run):
        def curl(args, **kwargs):
            if args[-1] == self.meta['url']:
                return subprocess.CompletedProcess(args,22,'403')
            self.assertIn('-C',args)
            with Path(args[args.index('-o')+1]).open('ab') as f:
                f.write(b'oy')
            return subprocess.CompletedProcess(args,0,'200')
        run.side_effect = curl
        (self.root/'toy.part').write_bytes(b't')
        info = dict(self.meta, fallback_urls=['https://backup.invalid'])
        for _ in range(2):
            d.acquire(self.root,'toy',info,False)
        self.assertEqual(run.call_count,2)
        self.assertEqual((self.root/'toy').read_bytes(),b'toy')

    @patch('download.subprocess.run')
    def test_two_denied_urls_report_one_file(self, run):
        run.return_value = subprocess.CompletedProcess([], 22, '403')
        info = dict(self.meta, fallback_urls=['https://backup.invalid/toy'])
        items = {'demo': dict(files={'toy.zip': info}, estimated_bytes=3)}
        self.assertEqual(d.run(items, self.root, False), 1)
        self.assertTrue(d.sys.stdout.getvalue().endswith(
            f"\n{self.root/'demo/raw/toy.zip'}\n"
            "  reason: HTTP 403 / curl 22；HTTP 403 / curl 22\n"
            "  URL: 以下链接对应同一个文件，任选一个下载即可\n"
            "    https://primary.invalid/toy\n"
            "    https://backup.invalid/toy\n"))

    @patch('download.subprocess.run')
    def test_continue_and_report(self, run):
        def curl(args, **kwargs):
            dest = Path(args[args.index('-o')+1])
            dest.write_bytes(b'bad' if dest.name == 'bad.part' else b'toy')
            return subprocess.CompletedProcess(args,0,'200')
        run.side_effect = curl
        items = {k:dict(files={k:self.meta},estimated_bytes=3) for k in ('bad','good')}
        self.assertEqual(d.run(items,self.root,False),1)
        self.assertIn('需手动下载',d.sys.stdout.getvalue())
        self.assertIn(str(self.root/'bad/raw/bad'), d.sys.stdout.getvalue())
        self.assertIn('  URL:\n    https://primary.invalid/toy\n', d.sys.stdout.getvalue())
        self.assertTrue((self.root/'good/raw/good').exists())
        self.assertFalse((self.root/'bad/raw/bad').exists())
        (self.root/'bad/raw/bad').write_bytes(b'toy')
        self.assertEqual(d.run(items,self.root,True),0)
        self.assertEqual(run.call_count,2)

    @patch.dict(os.environ, {}, clear=True)
    @patch('download.subprocess.run',side_effect=AssertionError)
    def test_bundle(self,run):
        with zipfile.ZipFile(self.root/'bindcraft2025.zip','w') as z:
            z.writestr('original/toy.csv',b'toy')
            z.writestr('extra',b'unused')
        info = dict(self.meta, archive_member='original/toy.csv')
        d.acquire(self.root,'toy.csv',info,True)
        self.assertFalse((self.root/'toy.csv').exists())
        d.acquire(self.root,'toy.csv',info,False)
        self.assertEqual((self.root/'toy.csv').read_bytes(),b'toy')
        self.assertFalse((self.root/'extra').exists())

    def test_manual(self):
        info = dict(manual_url='https://example.invalid',member='PUBLIC_RELEASE/README')
        with self.assertRaises(ValueError):
            d.acquire(self.root,'file.zip',info,False)
        with zipfile.ZipFile(self.root/'file.zip','w') as z:
            z.writestr(info['member'],b'toy')
        self.assertIn('已有',d.acquire(self.root,'file.zip',info,True))


if __name__ == '__main__':
    unittest.main()
