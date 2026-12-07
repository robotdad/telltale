import json
from pathlib import Path
import tempfile
import unittest
from prose_detector.common.paths import REPO_ROOT
from prose_detector.provenance.separate_generated_holdout import digest, preserve_gaps, provenance_gaps


class GeneratedHoldoutTests(unittest.TestCase):
    def fixture(self, ident='fixture'):
        return {'generation_id':ident,'requested_model':'requested-fixture-model','reported_model_ids':[],
                'prompt':'Write a fixture.','prompt_sha256':digest('Write a fixture.'),
                'text':'Generated fixture.','raw_text_sha256':digest('Generated fixture.'),
                'raw_artifact':'private://fixture.json','artifact_sha256':'fixture-hash'}

    def test_requested_model_without_returned_id_is_sufficient(self):
        self.assertEqual(provenance_gaps(self.fixture()), [])

    def test_missing_prompt_is_separated_and_not_reconstructed(self):
        bad=self.fixture('bad');bad['prompt']=None;bad['prompt_sha256']=None
        with tempfile.TemporaryDirectory() as folder:
            good,moved=preserve_gaps([self.fixture(),bad],Path(folder))
            self.assertEqual([r['generation_id'] for r in good],['fixture'])
            self.assertIsNone(moved[0]['prompt'])
            self.assertFalse(moved[0]['ad_hoc_holdout']['training_allowed'])
            saved=(Path(folder)/'generated.jsonl').read_bytes()
            preserve_gaps([bad],Path(folder))
            self.assertEqual(saved,(Path(folder)/'generated.jsonl').read_bytes())

    @unittest.skipUnless((REPO_ROOT/'data/usage/length-v1-generations.jsonl').exists(), 'Legacy generation usage records are outside the source distribution')
    def test_public_active_index_has_no_missing_prompt_samples(self):
        records=[json.loads(s) for s in (REPO_ROOT/'data/usage/length-v1-generations.jsonl').read_text().splitlines()]
        for r in records:
            if r['outcome']=='prose_candidate':
                self.assertTrue(r['recorded_prompt_available'])
                self.assertTrue(r['requested_model'])
                self.assertTrue(r['prompt_sha256'])

    def test_hash_mismatch_is_a_gap(self):
        record=self.fixture();record['text']+=' changed'
        self.assertIn('text_hash_mismatch',provenance_gaps(record))


if __name__=='__main__':unittest.main()
