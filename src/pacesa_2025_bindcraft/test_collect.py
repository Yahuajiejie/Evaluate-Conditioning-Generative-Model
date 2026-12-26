import csv
import hashlib
import io
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import collect
from collect import process, evidence


class ImportTest(unittest.TestCase):
    def test_alternate_downloads(self):
        meta = dict(url='https://primary.invalid/toy', fallback_urls=['https://secondary.invalid/toy'],
                    bytes=3, sha256=hashlib.sha256(b'toy').hexdigest())
        with tempfile.TemporaryDirectory() as tmp, patch.object(collect, 'staged_archive', return_value=None), \
                patch('shutil.which', return_value='curl'), patch('subprocess.run') as run, \
                patch('sys.stdout', new_callable=io.StringIO), patch('sys.stderr', new_callable=io.StringIO) as log:
            for code in ('403', '200'):
                path = Path(tmp)/f'{code}.zip'
                def curl(args, **kwargs):
                    first = args[-1] == meta['url']
                    if first and code == '403':
                        return subprocess.CompletedProcess(args, 22, '403')
                    Path(args[args.index('-o')+1]).write_bytes(b'bad' if first else b'toy')
                    return subprocess.CompletedProcess(args, 0, '200')
                run.side_effect = curl
                collect.fetch(path, meta)
                collect.fetch(path, meta)  # validated cache
                self.assertEqual(path.read_bytes(), b'toy')
                self.assertEqual([call.args[0][-1] for call in run.call_args_list],
                                 [meta['url'], *meta['fallback_urls']])
                run.reset_mock()
            self.assertIn('HTTP 403', log.getvalue())
            self.assertIn('SHA-256 mismatch', log.getvalue())

    def test_failure_keeps_other_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'BINDER_DATA_ROOT': tmp}), \
                patch.object(collect, 'fetch') as fetch, patch('sys.stdout', new_callable=io.StringIO):
            def fake_fetch(path, meta):
                if path.suffix == '.zip':
                    raise ValueError('HTTP 403')
                path.write_bytes(b'toy')
            fetch.side_effect = fake_fetch
            with self.assertRaisesRegex(SystemExit, 'Kept 2 verified files'):
                collect.collect()
            raw = Path(tmp).joinpath(*collect.KEY, 'raw')
            self.assertEqual({p.suffix for p in raw.iterdir()}, {'.csv', '.pdf'})

    def test_default_run(self):
        # Stop at the first fetch so the test cannot contact a data provider.
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True), \
                patch.object(collect, 'DEFAULT_ROOT', Path(tmp)/'data'), \
                patch.object(collect, 'fetch', side_effect=StopIteration) as fetch, \
                patch('sys.argv', ['collect.py']), patch('sys.stdout', new_callable=io.StringIO):
            for root in (collect.DEFAULT_ROOT, Path(tmp)/'cloud volume'/'new'):
                if root != collect.DEFAULT_ROOT:
                    os.environ['BINDER_DATA_ROOT'] = str(root)
                with self.assertRaises(StopIteration):
                    collect.main()
                raw = root.joinpath(*collect.KEY, 'raw')
                self.assertTrue(raw.is_dir())
                self.assertTrue(fetch.call_args.args[0].parent.samefile(raw))

    def test_archive_outside_data_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'example.zip'
            target = Path(tmp)/'data'/'toy.csv'
            target.parent.mkdir()
            with zipfile.ZipFile(source, 'w') as z:
                z.writestr('bindcraft2025/supplementary/toy.csv', b'toy')
            with patch.dict(os.environ, {'BINDCRAFT_ARCHIVE': str(source)}, clear=True):
                collect.fetch(target, dict(bytes=3, sha256=hashlib.sha256(b'toy').hexdigest()))
            self.assertEqual(target.read_bytes(), b'toy')

    def test_links(self):
        rows = [dict(Target='Toy', DesignName=str(i), Sequence=s, Length='1', Binding=b,
                     Average_i_pTM='0.45', Trajectory='example', Affinity_nM='')
                for i,(s,b) in enumerate(zip('AGGSV',['1','0','','','']))]
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(),'w') as z:
            for name,res in [('Toy_b1','ALA'),('Toy_b2','GLY'),('Other_b3','SER')]:
                z.writestr(name+'.pdb', 'ATOM      1  CA  LYS A   1\nATOM      2  CA  '+res+' B   1\n')
            dest = Path(tmp)
            report = process(rows,z,'Hotspots\nToy   mock',dest)
            self.assertEqual(report['counts'],dict(sequence_target_match=1,ambiguous=2,
                             target_review=1,unmatched=1,score_values=5))
            self.assertEqual(report['binding']['unknown'],3)
            self.assertEqual(report['targets_without_table_context'],[])
            with (dest/'outputs/scores.csv').open() as f:
                self.assertTrue(all(not r['structure_id'] for r in csv.DictReader(f)))
            self.assertFalse(evidence('Toy alone','Toy'))


if __name__=='__main__':
    unittest.main()
