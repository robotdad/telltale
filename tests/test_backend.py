import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request,urlopen
from http.server import HTTPServer

from prose_detector.backend.registry import Registry
from prose_detector.backend.service import DetectorBackend
from prose_detector.backend.scanner import document,windows,aggregate
from prose_detector.backend.http_api import handler
from prose_detector.models.encoder_input import canonical_text


def registry():
    return Registry(dict(schema_version=1,models=[dict(id=k,backbone='test/model',revision=k,run='test-v1',
        input_policy='encoder-layout-v2',adapter='unused:unused') for k in ('a-v1','b-v2','c-v3')]))


class Adapter:
    def __init__(self,score):self.score=score;self.calls=0;self.closed=False
    def predict(self,texts):self.calls+=1;return [self.score]*len(texts)
    def close(self):self.closed=True


class BackendTests(unittest.TestCase):
    def test_normalization_coordinates_cover_marks_hangul_and_long_prose(self):
        for text in ['\u1100\u1161\u11a8','\u09c7\u09be','e\u0301','ﬃ\u0301',' '.join(['word']*10000)+'\u00a0end']:
            doc=document(text)
            self.assertEqual(doc['canonical'],canonical_text(text))
            self.assertTrue(all(0<=w['start']<w['end']<=len(text) for w in doc['words']))

    def test_unrecognized_threshold_is_not_silently_ignored(self):
        r=registry()
        with patch.object(r,'create') as create:
            b=DetectorBackend(r)
            with self.assertRaises(ValueError):b.analyze(dict(text='text',model_ids=['a-v1'],threshold=.9))
            create.assert_not_called()

    def test_cached_analysis_is_serialized_across_calling_threads(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            r=registry();adapter=Adapter(.7)
            with patch.object(r,'create',return_value=adapter):
                b=DetectorBackend(r,Path(tmp)/'scores.sqlite')
                request=dict(text=' '.join(['word']*200),model_ids=['a-v1'])
                with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(b.analyze,[request]*3))
                self.assertEqual(adapter.calls,1)
                self.assertTrue(all(r['results']['a-v1']['flagged'] for r in results));b.close()

    def test_unicode_mapping_and_canonical_identity(self):
        raw='😀\n＃ Title\nFull ﬃ Straße can’t e\u0301.\nNext line.'
        doc=document(raw)
        self.assertEqual(doc['canonical'],canonical_text(raw))
        for word in doc['words']:
            original=raw[word['start']:word['end']]
            self.assertTrue(original)
            self.assertEqual(doc['utf16'][word['start']],len(raw[:word['start']].encode('utf-16-le'))//2)
        self.assertEqual(doc['canonical'],document('\t'.join(raw.split()))['canonical'])

    def test_complete_tail_coverage_and_bands(self):
        for nominal in (200,500):
            for size in (nominal,nominal+50,nominal*3+37):
                doc=document(' '.join('word'+str(i) for i in range(size)))
                plan=windows(doc,nominal)
                covered=set(i for w in plan for i in range(w['word_start'],w['word_end']))
                self.assertEqual(covered,set(range(size)))
                self.assertTrue(all(int(nominal*.9)<=w['actual_words']<=int(nominal*1.1) for w in plan))
                for w in plan:self.assertEqual(canonical_text(doc['text'][w['start']:w['end']]),w['text'])

    def test_short_and_empty_inputs_are_explicit(self):
        doc=document('Short poem.');self.assertEqual(windows(doc),[])
        self.assertEqual(windows(doc,short_policy='whole')[0]['kind'],'whole_short')
        self.assertEqual(windows(document('  ###  '),short_policy='whole'),[])
        result=aggregate(doc,[],[])
        self.assertEqual(result['status'],'unsupported_length');self.assertIsNone(result['flagged'])

    def test_overlapping_evidence_and_original_highlights(self):
        doc=document(' '.join(['word']*300));plan=windows(doc)
        result=aggregate(doc,plan,[.9,.1],include_word_scores=True)
        self.assertAlmostEqual(result['word_scores'][150]['score'],.5)
        self.assertEqual(result['highlighted_words'],200)
        self.assertAlmostEqual(result['document_score'],.9)
        self.assertIsNone(result['probability_ai'])
        self.assertTrue(result['highlights'][0]['end']<=len(doc['text']))

    def test_three_model_cascade_and_independent_results(self):
        r=registry();adapters={k:Adapter(s) for k,s in zip(r.models,[.7,.2,.9])}
        request=dict(text=' '.join(['word']*200),policy=dict(mode='cascade',combine='all',steps=[
            dict(model_id='a-v1'),dict(model_id='b-v2',when=dict(model_id='a-v1',minimum_score=.5)),
            dict(model_id='c-v3',when=dict(model_id='b-v2',maximum_score=.3))]))
        with patch.object(r,'create',side_effect=lambda k:adapters[k]):
            backend=DetectorBackend(r);result=backend.analyze(request);backend.close()
        self.assertEqual(list(result['results']),list(r.models))
        self.assertFalse(result['combined']['flagged'])
        self.assertTrue(result['combined']['complete'])

    def test_skipped_model_does_not_silently_count_as_agreement(self):
        r=registry()
        with patch.object(r,'create',return_value=Adapter(.1)):
            b=DetectorBackend(r)
            result=b.analyze(dict(text=' '.join(['word']*200),policy=dict(mode='cascade',combine='all',steps=[
                dict(model_id='a-v1'),dict(model_id='b-v2',when=dict(model_id='a-v1',minimum_score=.5))])))
            b.close()
        self.assertEqual(len(result['skipped']),1);self.assertIsNone(result['combined']['flagged'])

    def test_unknown_models_fail_before_any_inference(self):
        r=registry()
        with patch.object(r,'create') as create:
            b=DetectorBackend(r)
            with self.assertRaises(ValueError):b.analyze(dict(text='hello',model_ids=['a-v1','missing']))
            create.assert_not_called()

    def test_versioned_score_cache_avoids_repeat_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=registry();a=Adapter(.8)
            with patch.object(r,'create',return_value=a):
                b=DetectorBackend(r,Path(tmp)/'scores.sqlite')
                req=dict(text=' '.join(['word']*200),model_ids=['a-v1'])
                first=b.analyze(req);second=b.analyze(req)
                self.assertEqual(a.calls,1)
                self.assertEqual(first['results']['a-v1']['document_score'],second['results']['a-v1']['document_score'])
                self.assertEqual(second['results']['a-v1']['cache']['cached_windows'],1)
                b.close()

    def test_http_and_python_return_same_structure(self):
        r=registry()
        with patch.object(r,'create',return_value=Adapter(.8)):
            b=DetectorBackend(r)
            # No cache/torch in this transport test; server owns its synchronous backend.
            server=HTTPServer(('127.0.0.1',0),handler(b))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                body=dict(text=' '.join(['word']*200),model_ids=['a-v1'],document_policy={})
                with urlopen(Request(f'http://127.0.0.1:{server.server_port}/v1/analyze',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})) as response:
                    result=json.load(response)
                self.assertEqual(result['results']['a-v1']['document_score'],.8)
                self.assertEqual(result['protocol_version'],'document-backend-v1')
                self.assertEqual(result['results']['a-v1']['document_classification']['label'],'AI')
            finally:server.shutdown();thread.join();server.server_close();b.close()


if __name__=='__main__':unittest.main()
