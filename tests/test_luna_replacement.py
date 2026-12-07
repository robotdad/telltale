import unittest
from contextlib import nullcontext
import tempfile
from pathlib import Path
import json
from unittest.mock import patch
from prose_detector.generation import replace_luna_batch as repl
from prose_detector.generation.replace_luna_batch import replacement_job


class ReplacementTests(unittest.TestCase):
    def test_no_replacement_submission_while_original_is_cancelling(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); folder=root/'pilot-12/luna'; folder.mkdir(parents=True)
            (folder/'payload.json').write_bytes(b'[]')
            (folder/'requests.jsonl').write_text('')
            job={'batch_id':repl.ORIGINAL,'state':'processing','model':'gpt-6-luna','count':12,'payload_sha256':repl.batches.sha(b'[]')}
            (folder/'job.json').write_text(json.dumps(job))
            initial={'id':repl.ORIGINAL,'status':'in_progress','request_counts':{'total':12,'completed':0,'failed':0}}
            cancelling={**initial,'status':'cancelling'}
            with patch.object(repl.batches,'ROOT',root),patch.object(repl,'RECEIPT',root/'receipt.json'),patch.object(repl,'supervisor_lock',return_value=nullcontext()),patch.object(repl,'read_provider_keys',return_value={'openai':'synthetic'}),patch.object(repl.batches,'http',side_effect=[json.dumps(initial).encode(),json.dumps(cancelling).encode()]),patch.object(repl.batches,'submit_one') as submit:
                receipt=repl.replace(wait_seconds=0)
            self.assertEqual(receipt['status'],'cancellation_pending')
            self.assertEqual(receipt['old_provider_status'],'cancelling')
            submit.assert_not_called()

    def test_preserves_model_input_settings_and_upload(self):
        old={'batch_id':'old','state':'processing','model':'gpt-6-luna','max_output_tokens':128000,
             'input_file_id':'original-upload','payload_sha256':'payload-hash','prompt_hashes':{'a':'hash'},
             'submitted_at':'old-date','provider_status':'in_progress','error':'prior'}
        new=replacement_job(old)
        self.assertEqual(new['replacement_of_batch_id'],'old')
        self.assertEqual(new['input_file_id'],old['input_file_id'])
        self.assertEqual(new['payload_sha256'],old['payload_sha256'])
        self.assertEqual(new['prompt_hashes'],old['prompt_hashes'])
        self.assertEqual(new['max_output_tokens'],128000)
        self.assertNotIn('batch_id',new)
        self.assertNotIn('provider_status',new)
        self.assertEqual(new['state'],'prepared')
        self.assertEqual(old['state'],'processing')


if __name__=='__main__':unittest.main()
