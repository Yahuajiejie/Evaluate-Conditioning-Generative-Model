import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from collect import process, evidence


class ImportTest(unittest.TestCase):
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
