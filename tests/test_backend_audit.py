import tempfile
from pathlib import Path
import unittest

from prose_detector.backend.audit import contract,select_rows,run
from prose_detector.backend.service import DetectorBackend
from prose_detector.backend.registry import Registry
from prose_detector.backend.adapters import feature_connection
from tests.test_backend import registry,Adapter
from unittest.mock import patch


class BackendAuditTests(unittest.TestCase):
    def test_private_audit_refuses_external_destinations_and_existing_output_before_reading_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'result'
            with patch('prose_detector.backend.audit.read_lines') as read:
                with self.assertRaises(ValueError):run([],Path('private-input'),out,base='https://external.invalid')
                with self.assertRaises(ValueError):run([],Path('private-input'),out,per_cell=0)
                out.mkdir();(out/'summary.json').write_text('retained',encoding='utf-8')
                with self.assertRaises(ValueError):run([],Path('private-input'),out)
                read.assert_not_called()
                self.assertEqual((out/'summary.json').read_text(encoding='utf-8'),'retained')

    def test_gemma_feature_cache_survives_sequential_http_worker_threads_and_close(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as folder:
            with ThreadPoolExecutor(max_workers=1) as first:
                connection=first.submit(feature_connection,Path(folder)/'features.sqlite').result()
                first.submit(connection.execute,'CREATE TABLE test (value INTEGER)').result()
                first.submit(connection.execute,'INSERT INTO test VALUES (7)').result()
                first.submit(connection.commit).result()
            with ThreadPoolExecutor(max_workers=1) as second:
                value=second.submit(lambda:connection.execute('SELECT value FROM test').fetchone()[0]).result()
            self.assertEqual(value,7)
            connection.close()

    def test_contract_detects_changed_decisions_and_source_echo(self):
        r=registry();text=' '.join(['word']*200)
        with patch.object(r,'create',return_value=Adapter(.8)):
            b=DetectorBackend(r);response=b.analyze(dict(text=text,model_ids=['a-v1'],include_word_scores=True));b.close()
        self.assertEqual(contract(text,response,'a-v1'),[])
        self.assertEqual(response['analysis_settings'],dict(window_words=200,stride_fraction=.5,short_text_policy='unsupported',form='prose',document_policy=None,evidence_cutoffs={}))
        response['results']['a-v1']['flagged']=False
        self.assertIn('presence_decision',contract(text,response,'a-v1'))
        response['text']=text
        self.assertIn('no_source_body_echo',contract(text,response,'a-v1'))

    def test_selection_is_repeatable_and_known_errors_are_explicit(self):
        rows=[dict(id=str(i),kind='human',panel='original',genre='fiction',generator=None,condition='human') for i in range(40)]
        baseline={r['id']:r|dict(flagged=r['id']=='39') for r in rows}
        a=select_rows(rows,baseline,5);b=select_rows(list(reversed(rows)),baseline,5)
        self.assertEqual(a,b);self.assertIn('39',{r['id'] for r,_ in a})
        self.assertEqual(len([r for r,reason in a if reason=='stratified']),5)

    def test_failed_token_model_switch_can_recover_to_previous_model(self):
        class TokenAdapter:
            closed=False
            def close(self):self.closed=True
            def predict_words(self,texts):
                if self.closed:raise RuntimeError('adapter closed')
                return [[.8]*len(t.split()) for t in texts]
        made=[]
        class R(Registry):
            def create(self,key):
                if key=='broken':raise RuntimeError('model load failed')
                adapter=TokenAdapter();made.append(adapter);return adapter
        models=[dict(id=k,backbone='test',revision='one',run='test',adapter='unused:Adapter',output_type='token_evidence') for k in ['working','broken']]
        backend=DetectorBackend(R(dict(schema_version=1,models=models)))
        self.assertEqual(backend.predict_words('working',['alpha'])[0],[[.8]])
        with self.assertRaises(RuntimeError):backend.predict_words('broken',['beta'])
        self.assertIsNone(backend.loaded);self.assertIsNone(backend.adapter)
        self.assertEqual(backend.predict_words('working',['gamma'])[0],[[.8]])
        self.assertEqual(len(made),2);backend.close()


if __name__=='__main__':unittest.main()
