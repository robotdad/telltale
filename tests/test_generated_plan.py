"""Archived v1 generation-record checks; no private corpus or model execution."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
import unittest
from prose_detector.common.paths import REPO_ROOT
from prose_detector.generation.prompts import render_length_v1, render_natural_v1


@unittest.skipUnless((REPO_ROOT/'data/history/generation/fixed-human-1000-v1/generation-config.json').exists(), 'Archived v1 operational records are outside the source distribution')
class GeneratedPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=REPO_ROOT/'data/history/generation/fixed-human-1000-v1'
        cls.plan=json.loads((cls.root/'generation-config.json').read_text())
        for key in ('status_record','matrix','retained_index'):
            cls.plan[key]=str((cls.root/Path(cls.plan[key]).name).relative_to(REPO_ROOT))
        cls.plan['record']='docs/history/generation/GENERATION-RECORD-before-representative-v2.md'
        cls.status=json.loads((REPO_ROOT/cls.plan['status_record']).read_text())
        cls.rows=[json.loads(s) for s in (REPO_ROOT/cls.plan['matrix']).read_text().splitlines()]
        cls.retained=[json.loads(s) for s in (REPO_ROOT/cls.plan['retained_index']).read_text().splitlines()]
        cls.historical=[json.loads(s) for s in (cls.root/'reuse-matrix.jsonl').read_text().splitlines()]
        cls.humans={r['excerpt_id']:r for r in map(json.loads,(REPO_ROOT/'data/collections/fixed-human-1000-v1/human-index.jsonl').read_text().splitlines())}

    def test_every_frozen_parent_has_ten_unique_slots(self):
        self.assertEqual(len(self.rows),10000)
        self.assertEqual(len({r['target_slot_id'] for r in self.rows}),10000)
        self.assertEqual(dict(Counter(r['split'] for r in self.rows)),self.plan['full_collection_split_outcomes'])
        self.assertEqual(Counter(r['human_id'] for r in self.rows),Counter({h:10 for h in self.humans}))
        for r in self.rows+self.retained:
            human=self.humans[r['human_id']]
            self.assertEqual(r['human_text_sha256'],human['selected_text_sha256'])
            self.assertEqual((r['split'],r['leakage_group']),(human['split'],human['leakage_group']))

    def test_reuse_has_complete_evidence(self):
        selected=[r for r in self.rows+self.retained if r['provenance_eligible']]
        self.assertEqual(len(selected),2055)
        self.assertEqual(sum(r['provenance_eligible'] for r in self.rows),972)
        for r in selected:
            self.assertTrue(r['prompt_sha256'])
            self.assertEqual(r['brief_source_text_sha256'],r['human_text_sha256'])
            self.assertIn(r['model_provenance'],self.plan['accepted_provenance_evidence'])
            self.assertTrue(r['identity_evidence']['request']['sha256'])

    def test_freeze_binding_and_public_payload_boundary(self):
        freeze=REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json'
        self.assertEqual(hashlib.sha256(freeze.read_bytes()).hexdigest(),self.plan['human_freeze_sha256'])
        forbidden={'text','source_text','prompt','brief','generation'}
        def inspect(value):
            if isinstance(value,dict):
                self.assertFalse(forbidden.intersection(value))
                for child in value.values():inspect(child)
            elif isinstance(value,list):
                for child in value:inspect(child)
        inspect(self.rows+self.retained)
        self.assertFalse(self.status['generation_started'])

    def test_natural_prompts_and_target_lengths(self):
        for r in self.rows:
            human=self.humans[r['human_id']]
            self.assertEqual(r['target_words'],human['selected_words'] if human['natural_length_unit'] else 1050)
        self.assertIn('line and stanza breaks',render_natural_v1('poetry',68,'Assignment'))
        self.assertIn('greeting and closing',render_natural_v1('correspondence',120,'Assignment'))
        for genre,words in [('fiction',100),('poetry',0),('poetry',True)]:
            with self.assertRaises(ValueError):render_natural_v1(genre,words,'Assignment')

    def test_reuse_never_crosses_model_versions(self):
        originals={r['legacy_generation_id']:r for r in self.historical if r['provenance_eligible']}
        for r in self.rows:
            self.assertEqual(r['requested_model'],self.plan['models'][r['model_key']])
            if r['provenance_eligible']:
                self.assertEqual(originals[r['legacy_generation_id']]['requested_model'],r['requested_model'])
            else:self.assertIsNone(r['legacy_generation_id'])

    def test_retained_and_new_accounting_without_double_counting(self):
        self.assertEqual(dict(Counter(r['requested_model'] for r in self.retained)),self.plan['retained_models'])
        self.assertFalse(set(self.plan['models'].values()) & set(self.plan['retained_models']))
        self.assertEqual(len(self.rows)+len(self.retained),self.plan['total_outcomes'])
        self.assertEqual(sum(not r['provenance_eligible'] for r in self.rows),self.plan['new_requests'])
        self.assertEqual(self.plan['total_outcomes']-self.plan['reuse_candidates'],9028)

    def test_record_contains_exact_templates_and_agreed_models(self):
        record=(REPO_ROOT/self.plan['record']).read_text(encoding='utf-8')
        self.assertEqual(len(self.plan['current_model_keys']),6)
        self.assertEqual(len(self.plan['historical_model_keys']),4)
        for model in list(self.plan['models'].values())+list(self.plan['retained_models']):
            self.assertIn('| '+model+' |',record)
            self.assertNotRegex(model,r'astra|fable')
        blocks=re.findall(r'\x60\x60\x60text\n(.*?)\n\x60\x60\x60',record,re.S)
        self.assertEqual(blocks[0],render_length_v1('{brief}'))
        self.assertEqual(blocks[1],render_natural_v1('poetry',68,'{brief}').replace('68 words','{target_words} words'))
        self.assertEqual(blocks[2],render_natural_v1('correspondence',120,'{brief}').replace('120 words','{target_words} words'))


if __name__=='__main__':unittest.main()
