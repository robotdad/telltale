import unittest
from prose_detector.corpus.collect_fixed_plan import REPO_ROOT,VERSION,jl
from prose_detector.corpus.verify_collection_record import verify_record

class FrozenRecordTests(unittest.TestCase):
    def test_published_metadata_and_labels_reproduce_the_exact_frozen_plan(self):
        folder=REPO_ROOT/'data/collections'/VERSION
        result=verify_record(folder)
        self.assertTrue(result['public_record_verified'])
        self.assertEqual(result['human_count'],1000)
        self.assertEqual(result['remaining_acquisition'],0)
        forbidden={'text','raw_text','request_prompt','prompt','brief','raw_response'}
        def inspect(value):
            if isinstance(value,dict):
                self.assertFalse(forbidden.intersection(value))
                for child in value.values():inspect(child)
            elif isinstance(value,list):
                for child in value:inspect(child)
        for name in ['human-index.jsonl','sample-labels.jsonl','review-ledger.jsonl']:
            for row in jl(folder/name):inspect(row)

if __name__=='__main__':unittest.main()
