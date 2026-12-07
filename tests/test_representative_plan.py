"""Admission and accounting checks for the replacement generation design."""
from collections import Counter
import hashlib
import json
import unittest
from unittest.mock import patch
from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA
from prose_detector.generation.inspect_briefs import build
from prose_detector.provenance.audit_generated_plan import audit
from prose_detector.provenance.index_collection import index


def read_json(path):
    return json.loads((REPO_ROOT/path).read_text(encoding='utf-8'))


def rows(path):
    return [json.loads(s) for s in (REPO_ROOT/path).read_text().splitlines()]


class RepresentativePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=read_json('configs/generation_fixed_humans.json')
        cls.assignments=rows(cls.plan['assignment_index'])
        cls.slots=rows(cls.plan['matrix'])

    @unittest.skipUnless((REPO_ROOT/'data/history/generation/fixed-human-1000-v1/generation-config.json').exists(), 'Archived roster comparison requires retained legacy metadata')
    def test_roster_is_preserved_but_no_legacy_admission(self):
        old=read_json(self.plan['legacy_config'])
        for key in ('models','current_model_keys','historical_model_keys','excluded_model_lines'):
            self.assertEqual(self.plan[key],old[key])
        self.assertEqual(self.plan['new_requests'],8000)
        self.assertEqual(self.plan['reuse_candidates'],0)
        self.assertEqual(self.plan['retained_models'],{})
        self.assertTrue(all(r['legacy_generation_id'] is None for r in self.slots))

    def test_crossed_model_bank_and_group_accounting(self):
        bank={a['assignment_id']:a for a in self.assignments}
        self.assertEqual(len(bank),800)
        self.assertEqual(len({s['slot_id'] for s in self.slots}),8000)
        self.assertEqual(Counter(s['assignment_id'] for s in self.slots),Counter({a:10 for a in bank}))
        self.assertEqual(dict(Counter(s['split'] for s in self.slots)),self.plan['base_request_split_counts'])
        for slot in self.slots:
            assignment=bank[slot['assignment_id']]
            self.assertEqual(slot['split'],assignment['split'])
            self.assertEqual(slot['genre'],assignment['genre'])
            self.assertEqual(slot['requested_model'],self.plan['models'][slot['model_key']])

    def test_declared_coverage_and_lengths_reconcile(self):
        self.assertEqual(dict(Counter(a['genre'] for a in self.assignments)),self.plan['genre_counts'])
        self.assertEqual(dict(Counter(a['prompt_family'] for a in self.assignments)),self.plan['prompt_family_counts'])
        self.assertEqual(self.plan['selected_units_target_per_model'],1000)
        self.assertIsNone(self.plan['requested_word_count'])
        for a in self.assignments:
            self.assertIsNone(a['requested_word_count'])
            self.assertTrue(a['request_complete_work'])
            self.assertNotIn('target_words',a)
        templates=read_json(self.plan['prompt_templates'])
        for family in ('concise','contextual','constrained'):
            self.assertNotIn('target_words',templates[family])
            self.assertNotIn('approximately',templates[family])
        for genre,n in self.plan['genre_counts'].items():
            selected=[a for a in self.assignments if a['genre']==genre]
            self.assertEqual(Counter(a['subform'] for a in selected),Counter(self.plan['subform_counts'][genre]))
            self.assertEqual(Counter(a['prompt_family'] for a in selected),Counter(concise=n*2//5,contextual=n*2//5,constrained=n//5))

    def test_planned_bank_cannot_be_misreported_as_authored_or_generated(self):
        status=read_json(self.plan['status_record'])
        self.assertEqual(status['assignments_authored'],self.plan['briefs_prepared'])
        self.assertEqual(status['assignments_approved'],self.plan['briefs_approved'])
        self.assertLessEqual(status['requests_submitted'],self.plan['new_requests'])
        for assignment in self.assignments:
            self.assertIsNone(assignment['human_parent_id'])
            if assignment['brief_sha256']:
                self.assertTrue(assignment['topic_group'])
                self.assertIn(assignment['status'],{'draft_pending_user_review','approved'})
            else:
                self.assertIsNone(assignment['topic_group'])
                self.assertEqual(assignment['status'],'pending_authorship_and_review')
        self.assertIsNone(self.plan['automated_briefing_model'])
        self.assertFalse(self.plan['continuation_policy']['enabled'])
        self.assertEqual(self.plan['continuation_policy']['max_additional_calls'],0)
        self.assertTrue(self.plan['local_model_tasks_require_explicit_user_agreement'])
        self.assertTrue(self.plan['pretraining_research_refresh_required'])

    def test_retired_writers_fail_before_reading_or_writing_private_files(self):
        with patch('pathlib.Path.read_text',side_effect=AssertionError('must fail before I/O')):
            with self.assertRaisesRegex(RuntimeError,'Retired'):
                build(LOCAL_DATA/'briefs/fixed-human-1000-v1',REPO_ROOT/'data/unused.jsonl')
            with self.assertRaisesRegex(RuntimeError,'Retired'):
                audit(REPO_ROOT/'data/unused')
            with self.assertRaisesRegex(RuntimeError,'retired'):
                index(REPO_ROOT,REPO_ROOT/'data/usage',LOCAL_DATA/'generation')

    def test_human_freeze_unchanged(self):
        path=REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json'
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),self.plan['human_freeze_sha256'])


if __name__=='__main__':
    unittest.main()
