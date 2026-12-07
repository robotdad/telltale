import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from prose_detector.generation import mixed_collection as c, mixed_text as m


def output(text,outcome='response_with_text'):
    return dict(text=text,text_sha256=m.api.sha(text.encode()),outcome=outcome)


def anchor(words=190):
    text=' '.join(['human']*words)
    return dict(unit_id='a',genre='fiction',split='development',group='g',text=text,
                text_sha256=m.api.sha(text.encode()),before='human before',after='human after',source_ref='test')


class MixedCollectionTest(unittest.TestCase):
    def test_closed_short_forms_are_retained_without_another_request(self):
        cases=[dict(case_id='poem',model_key='sol',genre='poetry'),dict(case_id='prose',model_key='sol',genre='fiction')]
        attempts={r['case_id']:[dict(status='length_shortfall')] for r in cases}
        with patch.object(c,'closed_short_genres',return_value={'poetry','correspondence'}):
            self.assertEqual([r['case_id'] for r in c.retry_candidates(cases,attempts)],['prose'])
            self.assertEqual(c.case_disposition(cases[0],attempts['poem']),'retained_short_form')

    def test_model_extension_preserves_base_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'run';root.mkdir();public=Path(tmp)/'public';config=Path(tmp)/'desired.json'
            c.save(root/'config.json',dict(models=['sol'],max_total_attempts_per_case=3))
            row=anchor();row.update(parent_unit_id='parent',eligible_conditions=['append','prepend','infill'])
            c.save_lines(root/'anchors.jsonl',[row]);c.save_lines(root/'cases.jsonl',[])
            hashes={p.name:c.api.sha(p.read_bytes()) for p in root.iterdir()}
            c.save(root/'scope.json',dict(artifact_hashes=hashes))
            c.save(config,dict(models=['sol','terra'],max_total_attempts_per_case=3))
            with patch.object(c,'ROOT',root),patch.object(c,'PUBLIC',public),patch.object(c,'CONFIG',config),patch.object(c,'report',return_value={}):
                c.extend_models();c.extend_models();c.verify()
                self.assertEqual(c.collection_config()['models'],['sol','terra'])
                extra=c.mixed.read_lines(root/'extension-1/cases.jsonl')
                self.assertEqual(len(extra),3)
                self.assertTrue(all(r['model_key']=='terra' for r in extra))
                self.assertEqual(len(list(root.glob('extension-*'))),1)
            self.assertTrue(all(c.api.sha((root/p).read_bytes())==h for p,h in hashes.items()))

    def test_slow_model_does_not_hold_other_models_retries(self):
        cases=[dict(case_id='sol-short',model_key='sol'),dict(case_id='opus-pending',model_key='opus'),
               dict(case_id='opus-short',model_key='opus')]
        attempts={'sol-short':[dict(status='length_shortfall')],
                  'opus-pending':[dict(status='pending')],
                  'opus-short':[dict(status='length_shortfall')]}
        self.assertEqual([r['case_id'] for r in c.retry_candidates(cases,attempts)],['sol-short'])

    def test_completed_and_capped_cases_are_never_selected_for_retry(self):
        cases=[dict(case_id='done',model_key='sol'),dict(case_id='capped',model_key='sol')]
        attempts={'done':[dict(status='eligible')], 'capped':[dict(status='length_shortfall')]*3}
        self.assertEqual(c.retry_candidates(cases,attempts),[])

    def test_short_insert_can_support_a_mixed_window(self):
        r=c.assess(anchor(199),'append',output('generated'))
        self.assertEqual(r['status'],'eligible')
        self.assertEqual(r['ai_words'],1)
        self.assertFalse(r['supports_500_window'])

    def test_length_shortfall_and_500_comparison_do_not_conflict(self):
        self.assertEqual(c.assess(anchor(198),'append',output('generated'))['status'],'length_shortfall')
        self.assertEqual(c.assess(anchor(200),'append',output('generated'))['status'],'eligible')

    def test_three_attempts_total_never_four(self):
        short=dict(status='length_shortfall')
        self.assertEqual(c.disposition([short,short]),'needs_attempt')
        self.assertEqual(c.disposition([short,short,short]),'review_persistent_length_shortfall')
        with self.assertRaises(ValueError):c.disposition([short]*4)

    def test_first_success_stops_and_preserves_prior_failures(self):
        attempts=[dict(status='length_shortfall'),dict(status='eligible')]
        self.assertEqual(c.disposition(attempts),'eligible')
        self.assertEqual(len(attempts),2)

    def test_pending_and_non_length_failures_do_not_trigger_rerolls(self):
        self.assertEqual(c.disposition([dict(status='pending')]),'pending')
        r=c.assess(anchor(),'append',output('','refusal'))
        self.assertEqual(c.disposition([r]),'review_non_length_outcome')

    def test_natural_forms_keep_contiguous_offsets(self):
        parent=anchor();parent.update(genre='poetry',text='Title\nFirst line\nSecond line\nThird line\nFourth line\nFifth line',offsets=dict(anchor=[50,109]))
        row=c.natural_anchor(parent)
        self.assertEqual(row['eligible_conditions'],['append','prepend','infill'])
        self.assertEqual(row['before']+row['text']+row['after'],parent['text'][6:])
        for field,name in [('text','anchor'),('before','before'),('after','after')]:
            start,end=row['offsets'][name]
            self.assertEqual(parent['text'][start-50:end-50],row[field])


if __name__=='__main__':unittest.main()
