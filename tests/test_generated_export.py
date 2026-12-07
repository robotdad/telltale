"""Check the human-text boundary and content-bound release reviews."""
import hashlib
import tempfile
from pathlib import Path
import unittest
from prose_detector.provenance.export_generated import export, public_record


class GeneratedExportTests(unittest.TestCase):
    def fixture(self):
        record={'generation_id':'synthetic-fixture','label':'generated','outcome':'prose_candidate','requested_model':'fixture-model','actual_model_verified':False,'text':'Entirely synthetic fixture output.','prompt':'Write a synthetic fixture.','human_text':'PRIVATE HUMAN SENTINEL','raw_artifact':'PRIVATE LOCAL PATH','artifact_sha256':'fixture-original-hash'}
        for key,hashed in [('text','raw_text_sha256'),('prompt','prompt_sha256')]:
            record[hashed]=hashlib.sha256(record[key].encode()).hexdigest()
        review={'generation_id':record['generation_id'],'output_safe_to_share':True,'prompt_safe_to_share':True,'raw_text_sha256':record['raw_text_sha256'],'prompt_sha256':record['prompt_sha256']}
        return record,review

    def test_private_fields_never_exported(self):
        record,review=self.fixture();result=public_record(record,review)
        self.assertNotIn('human_text',result);self.assertNotIn('raw_artifact',result)
        self.assertIs(result['actual_model_verified'],False)

    def test_human_and_missing_prompt_refused(self):
        record,review=self.fixture();record['label']='human'
        with self.assertRaises(ValueError):public_record(record,review)
        record['label']='generated';record['prompt']=None
        with self.assertRaises(ValueError):public_record(record,review)

    def test_changed_text_invalidates_review(self):
        record,review=self.fixture();record['text']+=' changed'
        with self.assertRaises(ValueError):public_record(record,review)

    def test_no_output_on_invalid_batch(self):
        record,review=self.fixture();review['prompt_safe_to_share']=False
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'release'
            with self.assertRaises(ValueError):export([record],[review],out)
            self.assertFalse(out.exists())

    def test_bundle_includes_scripts_without_private_fields(self):
        record,review=self.fixture()
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'release'
            receipt=export([record],[review],out)
            self.assertEqual(receipt['human_records'],0)
            self.assertNotIn('PRIVATE HUMAN SENTINEL',(out/'generated.jsonl').read_text())
            self.assertTrue((out/'reproduction/prose_detector/generation/prompts.py').is_file())
            self.assertTrue((out/'reproduction/prose_detector/generation/generate_codex_corpus.py').is_file())


if __name__=='__main__':unittest.main()
