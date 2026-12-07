"""Credential-safe, network-free tests for the read-only preflight."""
import io
import os
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from prose_detector.generation.check_api_access import (
    NoRedirect, get_json, openai_batch_reference, probe_provider, read_provider_keys, safe_error,
)
from prose_detector.generation.inspect_briefs import code_block
from prose_detector.common.paths import REPO_ROOT


class APIPreflightTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt','Windows user environment lookup')
    def test_live_user_keys_override_stale_dotenv_without_environment_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'.env';path.write_text('OPENAI_API_KEY=old-synthetic\nANTHROPIC_API_KEY=old-second\n')
            with patch.object(os,'environ',{}),patch('winreg.OpenKey'),patch('winreg.QueryValueEx') as query:
                query.side_effect=lambda key,name:('current-'+name,1)
                result=read_provider_keys(path,include_user_environment=True)
                self.assertEqual(result['openai'],'current-OPENAI_API_KEY')
                self.assertEqual(result['anthropic'],'current-ANTHROPIC_API_KEY')
                self.assertNotIn('OPENAI_API_KEY',os.environ)

    def test_dotenv_parsing_does_not_evaluate_or_load_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'.env'
            path.write_text('export OPENAI_API_KEY="synthetic-file-key"\nANTHROPIC_API_KEY=synthetic-second-key # note\nUNRELATED=ignored\n')
            with patch('os.environ',{'OPENAI_API_KEY':'synthetic-process-key'}):
                self.assertEqual(read_provider_keys(path),{'openai':'synthetic-process-key','anthropic':'synthetic-second-key'})
                import os
                self.assertNotIn('ANTHROPIC_API_KEY',os.environ)

    def test_error_messages_and_unknown_fields_are_never_retained(self):
        body=json.dumps({'error':{'code':'invalid_api_key','type':'invalid_request_error',
                                'message':'Bad secret-sentinel','param':'secret-sentinel'}}).encode()
        self.assertEqual(safe_error(body),{'type':'invalid_request_error','code':'invalid_api_key'})
        error=HTTPError('https://api.openai.com/v1/models',401,'Unauthorized',{},io.BytesIO(body))
        with patch('prose_detector.generation.check_api_access.build_opener') as factory:
            factory.return_value.open.side_effect=error
            receipt,response=get_json('https://api.openai.com/v1/models',{'Authorization':'synthetic-header-secret'})
        self.assertIsNone(response)
        self.assertEqual(receipt['http_status'],401)
        self.assertNotIn('secret',json.dumps(receipt))

    def test_authenticated_requests_are_not_forwarded_on_redirect(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,'Found',{},'https://other.example/'))

    def test_batch_capability_is_read_from_documented_endpoint_row(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch('prose_detector.generation.check_api_access.build_opener') as factory:
                factory.return_value.open.return_value=io.BytesIO(b'| Batch | v1/batch | Supported |\n')
                result=openai_batch_reference('gpt-4o-2024-11-20',Path(folder))
            self.assertIs(result['supported'],True)
            self.assertTrue(result['source'].endswith('/gpt-4o.md'))

    def test_missing_credential_does_not_make_a_request(self):
        with patch('prose_detector.generation.check_api_access.get_json') as get:
            result=probe_provider('openai',None,['fixture-model'],Path('unused'))
        get.assert_not_called()
        self.assertFalse(result['authenticated'])

    def test_exact_missing_model_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch('prose_detector.generation.check_api_access.get_json',side_effect=[
                ({'http_status':200},{'data':[{'id':'different-model'}]}),
                ({'http_status':404},None),
            ]) as get:
                result=probe_provider('anthropic','synthetic-key',['claude-fixture'],Path(folder))
        self.assertFalse(result['models'][0]['available'])
        self.assertTrue(get.call_args.args[0].endswith('/claude-fixture'))

    @unittest.skipUnless((REPO_ROOT/'data/generation-plan/representative-v2/api-access-current.json').exists(), 'Private provider access receipt is outside the source distribution')
    def test_public_access_receipt_accounts_for_all_selected_models(self):
        config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text())
        receipt=json.loads((REPO_ROOT/config['api_access_receipt']).read_text())
        selected=set(config['models'].values())|set(config['retained_models'])
        checked={r['requested_model'] for p in receipt['providers'] for r in p['models']}
        self.assertEqual(checked,selected)
        self.assertEqual(receipt['generation_requests_submitted'],0)
        self.assertEqual(receipt['batches_submitted'],0)
        self.assertNotIn('Authorization',json.dumps(receipt))


class BriefInspectionTests(unittest.TestCase):
    def test_private_content_is_preserved_inside_an_adequate_code_fence(self):
        text='Synthetic assignment with ``` inside.'
        rendered=code_block(text)
        self.assertTrue(rendered.startswith('````text\n'))
        self.assertIn(text,rendered)

    @unittest.skipUnless((REPO_ROOT/'data/history/generation/fixed-human-1000-v1/brief-index.jsonl').exists(), 'Archived human-conditioned brief metadata is outside the source distribution')
    def test_public_brief_index_has_exactly_saved_or_pending_rows(self):
        config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text())
        rows=[json.loads(s) for s in (REPO_ROOT/'data/history/generation/fixed-human-1000-v1/brief-index.jsonl').read_text().splitlines()]
        self.assertEqual(len({r['human_id'] for r in rows}),1000)
        self.assertEqual(sum(bool(r['brief_sha256']) for r in rows),361)
        for r in rows:
            self.assertNotIn('brief',r)
            self.assertNotIn('prompt',r)
            self.assertNotIn('text',r)
            if not r['brief_sha256']:
                self.assertEqual(r['status'],'pending_preparation')
                self.assertIsNone(r['source_reference'])


if __name__=='__main__':unittest.main()
