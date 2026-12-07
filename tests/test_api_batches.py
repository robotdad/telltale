"""Provider payload and result/provenance handling; never makes network calls."""
import unittest
import tempfile
from pathlib import Path
import json
from unittest.mock import patch
from prose_detector.generation.api_batches import request_body,extract_result,submit_one,sha


class BatchTests(unittest.TestCase):
    def test_accepted_job_is_not_submitted_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'job.json';path.write_text(json.dumps({'provider':'openai','state':'submitted','batch_id':'synthetic-batch'}))
            with patch('prose_detector.generation.api_batches.http') as http:
                self.assertEqual(submit_one(path,{} )['batch_id'],'synthetic-batch')
                http.assert_not_called()

    def test_ambiguous_timeout_is_not_automatically_repeated(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);payload=b'{"requests": []}'
            (root/'payload.json').write_bytes(payload)
            job={'provider':'anthropic','state':'prepared','payload_sha256':sha(payload)}
            path=root/'job.json';path.write_text(json.dumps(job))
            with patch('prose_detector.generation.api_batches.http',side_effect=RuntimeError('network_error:TimeoutError')) as http:
                self.assertEqual(submit_one(path,{'anthropic':'synthetic-key'})['state'],'submission_uncertain')
                self.assertEqual(submit_one(path,{'anthropic':'synthetic-key'})['state'],'submission_uncertain')
                self.assertEqual(http.call_count,1)

    def test_exact_prompt_and_model_preserved_without_style_or_length_wrapper(self):
        prompt='Write a story about an empty theatre.'
        a=request_body('gpt-6.2-sol',prompt,128000)
        self.assertEqual(a['input'],prompt)
        self.assertEqual(a['max_output_tokens'],128000)
        self.assertNotIn('temperature',a)
        b=request_body('claude-opus-5-5',prompt,128000)
        self.assertEqual(b['messages'],[{'role':'user','content':prompt}])
        self.assertNotIn('thinking',b)

    def test_openai_only_visible_text_and_truncation_label(self):
        item={'response':{'body':{'status':'incomplete','incomplete_details':{'reason':'max_output_tokens'},'output':[{'type':'reasoning','summary':[]},{'type':'message','content':[{'type':'output_text','text':'A door opened'}]}]}}}
        result=extract_result('openai',item)
        self.assertEqual(result['text'],'A door opened')
        self.assertEqual(result['outcome'],'truncated')

    def test_claude_thinking_is_not_in_prose(self):
        item={'result':{'type':'succeeded','message':{'model':'claude-sonnet-5-5','stop_reason':'end_turn','content':[{'type':'thinking','thinking':'private reasoning'},{'type':'text','text':'The story.'}],'usage':{'output_tokens':10}}}}
        result=extract_result('anthropic',item)
        self.assertEqual(result['text'],'The story.')
        self.assertEqual(result['outcome'],'response_with_text')

    def test_request_errors_and_refusals_are_not_prose_success(self):
        self.assertEqual(extract_result('openai',{'error':{'code':'invalid_request'}})['outcome'],'failed')
        item={'result':{'type':'succeeded','message':{'stop_reason':'refusal','content':[{'type':'text','text':'Refusal.'}]}}}
        self.assertEqual(extract_result('anthropic',item)['outcome'],'refusal')


if __name__=='__main__':unittest.main()
