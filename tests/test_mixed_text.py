import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prose_detector.generation import mixed_text as m
from prose_detector.corpus.acquire_mixed import PlainHTML
from prose_detector.corpus import acquire_mixed as acquisition


def anchor():
    text='The human anchor stays exactly as written. \nA second line follows.'
    return dict(unit_id='sample',genre='fiction',split='development',group='author-one',
                text=text,text_sha256=m.api.sha(text.encode()),before='Before.',after='After.',source_ref='https://example.org/source')


class MixedTextTest(unittest.TestCase):
    def test_saved_utf8_response_resumes_without_another_api_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'job.json'
            m.save(path,dict(provider='openai',state='direct_background_running'))
            request=dict(custom_id='one',assignment_id='a',prompt_sha256='hash',split='development',
                         genre='poetry',requested_model='gpt-6-luna',exact_request_body={})
            m.save_lines(root/'requests.jsonl',[request])
            response=root/'direct/one';response.mkdir(parents=True)
            (response/'started.json').write_bytes(b'{}')
            body=dict(model='gpt-6-luna',status='completed',output=[dict(type='message',content=[dict(type='output_text',text='Saved \u201cwords\u201d.')])])
            (response/'response.json').write_bytes(json.dumps(body,ensure_ascii=False).encode('utf-8'))
            original=Path.read_text
            def checked_read(p,*args,**kwargs):
                self.assertEqual(kwargs.get('encoding'),'utf-8')
                return original(p,*args,**kwargs)
            with patch.object(Path,'read_text',checked_read),patch.object(m.api,'http') as http:
                m.direct(path,{'openai':'test-only'})
                http.assert_not_called()
            rows=m.read_lines(root/'outputs.jsonl')
            self.assertEqual(rows[0]['text'],'Saved \u201cwords\u201d.')

    def test_background_direct_owner_is_not_polled_or_submitted_by_collector(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);m.save(root/'opus/job.json',dict(state='direct_background_running'))
            with patch.object(m,'verify'),patch.object(m,'read_provider_keys',return_value={}),patch.object(m,'status_report',return_value=[]),patch.object(m.api,'poll_one') as poll,patch.object(m.api,'submit_one') as submit:
                m.tick(root,'poll');m.tick(root,'submit')
                poll.assert_not_called();submit.assert_not_called()

    def test_anthropic_missing_canceled_result_blocks_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'job.json'
            m.save(path,dict(provider='anthropic',batch_id='known',state='direct_background_pending'))
            m.save_lines(root/'requests.jsonl',[dict(custom_id='one')])
            status=dict(processing_status='ended',request_counts=dict(succeeded=0,canceled=1))
            with patch.object(m.api,'http',side_effect=[json.dumps(status).encode(),b'']):
                with self.assertRaisesRegex(RuntimeError,'missing request outcomes'):
                    m.recover_cancelled(path,{'anthropic':'test-only'},ready_state='direct_background_pending')

    def test_historical_models_cannot_prepare_new_mixed_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'anchors.jsonl';source.write_text(json.dumps(anchor())+'\n')
            config=root/'config.json'
            for model in ('gpt4o','opus45','sonnet46','sol56'):
                config.write_text(json.dumps(dict(models=[model],request_cap=3)))
                with patch.object(m,'check'),self.assertRaisesRegex(ValueError,'Historical-only model'):
                    m.prepare(source,config,root/model)
                self.assertFalse((root/model).exists())

    def test_offsets_preserve_every_human_character_in_three_conditions(self):
        for condition in m.CONDITIONS:
            row=anchor()
            output='Generated Ω words.\nNext line.'
            doc=m.assemble(row,condition,output)
            self.assertEqual(doc['text_sha256'],m.api.sha(doc['text'].encode()))
            for span in doc['spans']:
                text=doc['text'][span['start']:span['end']]
                if span['origin']=='ai':self.assertEqual(text,output)
                if span['origin']=='human':self.assertIn(text,(row['text'],row['before'],row['after']))
            self.assertEqual(sum(s['end']-s['start'] for s in doc['spans']),len(doc['text']))

    def test_infill_does_not_send_hidden_original(self):
        row=anchor()
        self.assertNotIn(row['text'],m.prompt(row,'infill'))
        self.assertIn(row['before'],m.prompt(row,'infill'))
        row['text_sha256']='bad'
        with self.assertRaises(ValueError):m.checked_anchor(row)

    def test_copying_diagnostic_retains_response(self):
        row=anchor()
        doc=m.assemble(row,'append',row['text'])
        self.assertTrue(doc['exact_context_echo'])
        self.assertTrue(doc['context_copy_candidates'])

    def test_cap_and_immutable_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'anchors.jsonl';source.write_text(json.dumps(anchor())+'\n')
            config=root/'config.json';config.write_text(json.dumps(dict(models=['sol'],request_cap=2)))
            with patch.object(m,'check'):
                with self.assertRaises(ValueError):m.prepare(source,config,root/'too-many')
                self.assertFalse((root/'too-many').exists())
                config.write_text(json.dumps(dict(models=['sol'],request_cap=3)))
                m.prepare(source,config,root/'run')
            m.verify(root/'run')
            (root/'run/anchors.jsonl').write_text('changed')
            with self.assertRaises(ValueError):m.verify(root/'run')

    def test_ambiguous_direct_call_never_automatically_replays(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'job.json'
            m.save(path,dict(provider='openai',state='ready_direct'))
            req=dict(custom_id='id',exact_request_body={})
            m.save_lines(path.parent/'requests.jsonl',[req])
            with patch.object(m.api,'http',side_effect=RuntimeError('network_error')) as http:
                with self.assertRaises(RuntimeError):m.direct(path,{'openai':'test-only'})
                with self.assertRaises(FileExistsError):m.direct(path,{'openai':'test-only'})
                self.assertEqual(http.call_count,1)

    def test_html_blocks_retain_structure_without_script_text(self):
        parser=PlainHTML()
        parser.feed('<head><script>bad</script></head><p>One &amp; two.</p><p>Next.</p>')
        text=''.join(parser.parts)
        self.assertNotIn('bad',text)
        self.assertIn('One & two.',text)
        self.assertIn('\n',text)

    def test_acquisition_review_upgrade_preserves_original_and_prior_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);manifest=root/'manifest.jsonl'
            row=dict(document_id='new',url='https://example.org/original',genre='poetry',authors=['New Writer'],
                     work_id='new',format='text',review_status='candidate_intake',year=None)
            m.save_lines(manifest,[row])
            with patch.object(acquisition,'ROOT',root/'acquisition'),patch.object(acquisition,'check'),patch.object(acquisition,'get',return_value=b'First line.\nSecond line.') as fetch:
                acquisition.acquire(manifest)
                row.update(year=2000,review_status='approved_source',date_evidence='Published 2000',rights_url='https://example.org/terms',rights_evidence='Recorded')
                m.save_lines(manifest,[row])
                acquisition.acquire(manifest)
                self.assertEqual(fetch.call_count,1)
                receipt=next((root/'acquisition').glob('sources/*/receipt.json'))
                saved=json.loads(receipt.read_text())
                self.assertEqual(saved['decision_history'][0]['review_status'],'candidate_intake')
                self.assertEqual((receipt.parent/'original').read_bytes(),b'First line.\nSecond line.')

    def test_missing_completed_batch_result_blocks_direct_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'job.json'
            m.save(path,dict(provider='openai',batch_id='known',state='switch_requested'))
            req=dict(custom_id='one',assignment_id='a',prompt_sha256='hash',split='train',genre='fiction',requested_model='model')
            m.save_lines(root/'requests.jsonl',[req])
            status=dict(status='cancelled',request_counts=dict(completed=1))
            with patch.object(m.api,'http',return_value=json.dumps(status).encode()):
                with self.assertRaises(RuntimeError):m.recover_cancelled(path,{'openai':'test-only'})
            self.assertEqual(json.loads(path.read_text())['state'],'switch_requested')

    def test_numeric_blog_ids_remain_distinct_author_identities(self):
        from prose_detector.corpus.expand_mixed_collection import author_id
        self.assertNotEqual(author_id('blogger-id:123'),author_id('blogger-id:456'))

    def test_local_archive_snapshot_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(acquisition,'ROOT',Path(tmp)),patch.object(acquisition,'check'):
                decision=dict(document_id='member:1',authors=['Writer'],genre='fiction')
                acquisition.import_local(decision,b'<original/>','A paragraph.\n\nNext paragraph.',{'member':'one.xml'},'XML paragraphs')
                with self.assertRaises(ValueError):
                    acquisition.import_local(decision,b'<changed/>','A paragraph.\n\nNext paragraph.',{'member':'one.xml'},'XML paragraphs')
