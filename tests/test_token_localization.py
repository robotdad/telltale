import tempfile
from pathlib import Path
import unittest

from prose_detector.backend.scanner import document,windows
from prose_detector.backend.token_scanner import token_words,aggregate_words
from prose_detector.backend.service import DetectorBackend
from prose_detector.training.token_c_common import row_token_weights,boundary_metrics,epoch_decision


class TokenLocalizationTests(unittest.TestCase):
    def test_poetry_errors_remain_visible_but_do_not_rank_the_primary_epoch(self):
        def row(kind,genre,flagged):
            return dict(kind=kind,genre=genre,flagged=flagged,group='one',status='scored',selection_eligible=True,human_characters=10,highlighted_human_characters=0,ai_characters=10 if kind=='mixed' else 0,highlighted_ai_characters=10 if kind=='mixed' else 0)
        result=epoch_decision([row('human','fiction',False),row('human','poetry',True),row('mixed','fiction',True)],1,.9,0)
        self.assertTrue(result['eligible'])
        self.assertEqual(result['poetry']['human_false_flags'],1)
        self.assertEqual(result['human']['human_false_flags'],0)

    def test_subword_means_ignore_special_tokens_and_cover_unicode_words(self):
        self.assertEqual(token_words('alpha beta',[(0,0),(0,2),(2,5),(6,10),(0,0)],[1,.2,.8,.9,1]),[.5,.9])
        self.assertEqual(token_words('é 😀',[(0,1),(2,3)],[.1,.7]),[.1,.7])
        with self.assertRaises(ValueError):token_words('missing',[(0,0)],[.5])

    def test_token_evidence_does_not_smear_one_word_across_a_window(self):
        doc=document('one two three');planned=windows(doc,200,short_policy='whole')
        result=aggregate_words(doc,planned,[[.1,.9,.1]],.8,True)
        self.assertEqual(result['highlighted_words'],1)
        self.assertEqual(doc['text'][result['highlights'][0]['start']:result['highlights'][0]['end']],'two')
        self.assertEqual(result['document_score'],.9)

    def test_overlapping_windows_average_each_word_individually(self):
        doc=document('a b c')
        plan=[dict(text='a b',word_start=0,word_end=2,start=0,end=3),dict(text='b c',word_start=1,word_end=3,start=2,end=5)]
        result=aggregate_words(doc,plan,[[.2,.8],[.4,.9]],.7,True)
        self.assertAlmostEqual(result['word_scores'][1]['score'],.6)
        self.assertEqual(result['highlighted_words'],1)

    def test_ignored_labels_have_zero_loss_and_origin_weights_survive(self):
        row=dict(token_labels=[-100,0,1,-100],token_loss_weight_by_origin={'0':2.,'1':3.})
        self.assertEqual(row_token_weights(row),[0,2,3,0])

    def test_registry_token_model_cache_is_reused_across_cutoffs(self):
        class Adapter:
            calls=0
            def predict_words(self,texts):
                self.calls+=1;return [[.8]*len(t.split()) for t in texts]
            def close(self):pass
        from prose_detector.backend.registry import Registry
        adapter=Adapter()
        class R(Registry):
            def create(self,key):return adapter
        config=dict(schema_version=1,models=[dict(id='token',backbone='fake',revision='one',run='test',adapter='unused:Adapter',input_policy='encoder-layout-v2',output_type='token_evidence',cutoff=.7)])
        with tempfile.TemporaryDirectory() as folder:
            registry=R(config);backend=DetectorBackend(registry,Path(folder)/'scores.sqlite')
            request=dict(text='alpha beta',model_ids=['token'],window_words=200,short_text_policy='whole')
            self.assertTrue(backend.analyze(request)['results']['token']['flagged'])
            registry.models['token']['cutoff']=.9
            self.assertFalse(backend.analyze(request)['results']['token']['flagged'])
            self.assertEqual(adapter.calls,1);backend.close()

    def test_boundary_metrics_report_missing_predictions(self):
        row=dict(kind='mixed',text='human ai',spans=[dict(origin='human',start=0,end=5),dict(origin='ai',start=6,end=8)])
        result=boundary_metrics(row,[],document(row['text']))
        self.assertEqual(result['true_boundaries'],1);self.assertEqual(result['true_boundaries_found'],0)


if __name__=='__main__':unittest.main()
