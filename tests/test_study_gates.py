"""Prevent accidental small-pilot training and train/test leakage."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from prose_detector.training.train_study import load_manifest, epoch_rows
from prose_detector.evaluation.score_study import threshold_for_humans

class StudyGates(unittest.TestCase):
    def check_rows(self,rows,ready=True):
        with tempfile.TemporaryDirectory(prefix='prose-study-gate-') as directory:
            folder=Path(directory)
            body=''.join(json.dumps(r)+'\n' for r in rows).encode()
            (folder/'rows.jsonl').write_bytes(body)
            (folder/'manifest.json').write_text(json.dumps({'ready_for_training':ready,'rows_file':'rows.jsonl',
                'rows_sha256':hashlib.sha256(body).hexdigest(),'held_out_generator_families':['unseen']}))
            return load_manifest(folder/'manifest.json')

    def rows(self):
        return [{'id':str(i),'label':0,'split':'test' if i==1999 else 'train',
            'text':str(i)+' '+'word '*160,'leakage_groups':['author:'+str(i)],
            'review':{'accepted':True}} for i in range(2000)]

    def test_unreviewed_and_small_runs_fail(self):
        with self.assertRaises(ValueError):self.check_rows([],False)
        with self.assertRaises(AssertionError):self.check_rows(self.rows()[:10])

    def test_author_leakage_rejected(self):
        rows=self.rows();rows[-1]['leakage_groups']=rows[0]['leakage_groups']
        with self.assertRaises(AssertionError):self.check_rows(rows)

    def test_duplicate_window_rejected(self):
        rows=self.rows();rows[-1]['text']=rows[0]['text']
        with self.assertRaises(AssertionError):self.check_rows(rows)

    def test_heldout_generator_cannot_train(self):
        rows=self.rows();rows.append({**rows[0],'id':'generated','label':1,'parent_id':'0',
            'generator_family':'unseen','text':'generated '+'word '*160})
        with self.assertRaises(AssertionError):self.check_rows(rows)

    def test_balanced_family_rotation(self):
        human={'id':'h','label':0,'split':'train'}
        rows=[human]+[{'id':name,'parent_id':'h','label':1,'split':'train','generator_family':name} for name in ['a','b']]
        self.assertEqual({r['id'] for r in epoch_rows(rows,0,42)},{'h','a'})
        self.assertEqual({r['id'] for r in epoch_rows(rows,1,42)},{'h','b'})

    def test_threshold_handles_ties_conservatively(self):
        scores=[.4]*99+[.9]
        threshold=threshold_for_humans(scores)
        self.assertEqual(sum(s>=threshold for s in scores),1)

if __name__=='__main__':unittest.main()
