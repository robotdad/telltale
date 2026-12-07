import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from prose_detector.backend.document_policy import classify_fraction, summarize_document, validate_policy
from prose_detector.backend.scanner import document, windows, aggregate
from prose_detector.backend.service import DetectorBackend
from prose_detector.evaluation.document_policy_replay import replay
from prose_detector.backend.scanner import digest
from tests.test_backend import registry, Adapter


class DocumentPolicyTests(unittest.TestCase):
    def test_inclusive_boundaries_and_gap(self):
        policy = {}
        for highlighted, expected in [(0,'Human'),(10,'Human'),(11,'Mixed'),(79,'Mixed'),(80,'AI'),(100,'AI')]:
            self.assertEqual(classify_fraction(highlighted,100,policy),expected)
        self.assertEqual(classify_fraction(60,100,dict(ai_minimum_fraction=.6)), 'AI')
        self.assertIsNone(classify_fraction(0,0,policy))
        self.assertIsNone(classify_fraction(0,100,policy,False))
        self.assertIsNone(classify_fraction(0,100,None))

    def test_invalid_policy_rejected_before_inference(self):
        for policy in [False, [], {'extra':1}, {'ai_minimum_fraction':True}, {'ai_minimum_fraction':float('nan')}, {'ai_minimum_fraction':float('inf')}, {'ai_minimum_fraction':'0.8'}, {'ai_minimum_fraction':1.1}, {'ai_minimum_fraction':.1}]:
            with self.subTest(policy=policy), self.assertRaises(ValueError):validate_policy(policy)
            r=registry()
            with patch.object(r,'create') as create:
                with self.assertRaises(ValueError):DetectorBackend(r).analyze(dict(text='word',model_ids=['a-v1'],document_policy=policy))
                create.assert_not_called()

    def test_unicode_character_union_not_word_or_utf16_fraction(self):
        doc=document('  😀 aaaaaaaa  ')
        plan=windows(doc,short_policy='whole')
        result=aggregate(doc,plan,[.8])
        result['highlights']=[dict(start=2,end=3)]
        summary=summarize_document(doc,result,{})
        self.assertEqual(summary['highlighted_characters'],1)
        self.assertEqual(summary['analyzed_characters'],10)
        self.assertEqual(summary['label'],'Human')
        self.assertTrue(summary['any_ai_evidence'])
        self.assertEqual(summary['ai_highlight_fraction'],.1)

    def test_overlap_not_double_counted_and_partial_not_labeled(self):
        doc=document('a b c d')
        result=dict(windows=[dict(start=0,end=5),dict(start=2,end=7)],highlights=[dict(start=0,end=3),dict(start=2,end=5)],scored_words=4,flagged=True)
        summary=summarize_document(doc,result,{})
        self.assertEqual(summary['analyzed_characters'],7)
        self.assertEqual(summary['highlighted_characters'],5)
        result['windows']=result['windows'][:1];result['scored_words']=3
        self.assertIsNone(summarize_document(doc,result,{})['label'])

    def test_policy_changes_reuse_cache_and_preserve_flags(self):
        with tempfile.TemporaryDirectory() as folder:
            r=registry();adapter=Adapter(.8)
            with patch.object(r,'create',return_value=adapter):
                backend=DetectorBackend(r,Path(folder)/'scores.sqlite')
                request=dict(text=' '.join(['word']*200),model_ids=['a-v1'])
                first=backend.analyze(request)['results']['a-v1']
                second=backend.analyze(request|dict(document_policy={}))['results']['a-v1']
                third=backend.analyze(request|dict(document_policy=dict(ai_minimum_fraction=1)))['results']['a-v1']
                self.assertIsNone(first['document_classification']['label'])
                self.assertEqual(second['document_classification']['label'],'AI')
                self.assertEqual(third['document_classification']['label'],'AI')
                self.assertTrue(second['flagged']);self.assertEqual(second['threshold'],.5)
                self.assertEqual(adapter.calls,1)
                self.assertEqual(first['highlights'],third['highlights'])
                json.dumps(third,allow_nan=False)
                backend.close()

    def test_replay_matches_api_character_policy_without_exporting_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);text='private distinctive source'
            row=dict(id='fixture',text=text,text_sha256=digest(text),genre='correspondence',kind='human',panel='control',split='internal_test',generator=None)
            fixture=root/'fixture.jsonl';fixture.write_text(json.dumps(row)+'\n',encoding='utf-8')
            result=aggregate(document(text),windows(document(text),short_policy='whole'),[.8])
            prediction={k:v for k,v in row.items() if k!='text'}|dict(model_id='a-v1',cutoff=.5,window_words=200,canonical_words=3,status='scored',flagged=True,highlights=result['highlights'])
            predictions=root/'predictions.jsonl';predictions.write_text(json.dumps(prediction)+'\n',encoding='utf-8')
            report=replay(predictions,[fixture],root/'out')
            self.assertEqual(report['slices']['all']['labels'],{'AI':1})
            exported=json.loads((root/'out/predictions.jsonl').read_text(encoding='utf-8'))
            self.assertEqual(exported['document_classification'],summarize_document(document(text),result,{}))
            self.assertNotIn(text,(root/'out/predictions.jsonl').read_text(encoding='utf-8'))
            prediction['text_sha256']='wrong';predictions.write_text(json.dumps(prediction)+'\n',encoding='utf-8')
            with self.assertRaises(ValueError):replay(predictions,[fixture],root/'bad')


if __name__=='__main__':unittest.main()
