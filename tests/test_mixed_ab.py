import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from prose_detector.training.mixed_ab_common import grouped_order,development_decision,selection_key,binary_metrics,bootstrap
from prose_detector.training.ettin_mixed_runtime import dependency_ready,evaluate,LiveEttinAdapter


def row(kind='ai',panel='original',flagged=True,genre='fiction',**extra):
    return dict(kind=kind,panel=panel,flagged=flagged,genre=genre,group='g',status='scored',canonical_words=200,selection_eligible=True,human_characters=100 if kind!='ai' else 0,highlighted_human_characters=0,ai_characters=100 if kind!='human' else 0,highlighted_ai_characters=100 if flagged and kind!='human' else 0,**extra)


class MixedABTests(unittest.TestCase):
    def test_epoch_evaluation_uses_common_scanner_and_exports_only_metadata(self):
        import json
        from unittest.mock import MagicMock
        from prose_detector.backend.scanner import digest
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);text=' '.join(['Human']*200)
            fixture=dict(id='h',parent_unit_id='h',group='h-group',kind='human',panel='original',text=text,text_sha256=digest(text),genre='fiction',split='development',generator=None,condition='human',copying_status='human',selection_eligible=True,ai_words=0,spans=[dict(origin='human',start=0,end=len(text))])
            spec=dict(id='epoch-one',backbone='test',revision='one',run='test',input_policy='encoder-layout-v2')
            with patch.object(LiveEttinAdapter,'predict',lambda self,texts:[.1]*len(texts)):
                records,result=evaluate(root,MagicMock(),None,spec,[fixture],'development-A-epoch-1')
            self.assertEqual(records[0]['flagged'],False)
            self.assertEqual(result['overall']['human_false_flags'],0)
            exported=json.loads((root/'results/development-A-epoch-1-predictions.jsonl').read_text(encoding='utf-8'))
            self.assertNotIn('text',exported);self.assertNotIn('spans',exported)

    def test_group_shuffle_visits_every_input_once_and_interleaves_siblings(self):
        rows=[dict(group=x) for x in ('a','a','a','b','b','b','c','c','c')]
        order=grouped_order(rows,1)
        self.assertEqual(sorted(order),list(range(9)))
        self.assertEqual(len({rows[i]['group'] for i in order[:3]}),3)
        self.assertEqual(order,grouped_order(rows,1))

    def test_human_flag_blocks_perfect_ai_recall_and_ambiguous_positives_do_not_select(self):
        rows=[row('human',flagged=True)]+[row(panel=p) for p in ('original','conditional_isolated','mixed')]
        decision=development_decision(rows,0,1);self.assertFalse(decision['eligible'])
        rows[0]['flagged']=False;good=development_decision(rows,0,2);self.assertTrue(good['eligible'])
        self.assertGreater(selection_key(good),selection_key(decision))
        rows.append(row(panel='conditional_isolated',flagged=False));rows[-1]['selection_eligible']=False
        self.assertEqual(development_decision(rows,0,2)['macro_ai_recall'],1)

    def test_human_highlight_spill_blocks_selection_even_with_no_human_document_flags(self):
        rows=[row('human',flagged=False),row('mixed',panel='mixed')];rows[-1]['highlighted_human_characters']=1
        self.assertFalse(development_decision(rows,0,1)['eligible'])

    def test_unsupported_is_explicit_and_short_examples_do_not_inflate_primary_recall(self):
        r=row();r['status']='unsupported_length';r['flagged']=None
        self.assertEqual(binary_metrics([r])['ai_documents'],0)
        rows=[row('human',flagged=False),row()];rows[-1]['canonical_words']=12
        self.assertEqual(development_decision(rows,0,1)['cohort_macro_recall']['original'],0)

    def test_waits_for_complete_gemma_state_and_both_full_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'full').mkdir();config=dict(dependency_root=directory,dependency_models=['g1','g2'])
            with patch('prose_detector.training.ettin_mixed_runtime.read',return_value=dict(state='running')):self.assertFalse(dependency_ready(config))
            with patch('prose_detector.training.ettin_mixed_runtime.read',return_value=dict(state='complete')):self.assertFalse(dependency_ready(config))

    def test_zero_event_bootstrap_does_not_claim_population_zero(self):
        result=bootstrap([row('human',flagged=False)],replicates=20)
        self.assertGreater(result['zero_human_flags_group_upper95'],0)


if __name__=='__main__':unittest.main()
