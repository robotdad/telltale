import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from prose_detector.generation import supplement as s


class SupplementTests(unittest.TestCase):
    def test_real_fifty_brief_bank_and_pilot_arithmetic(self):
        bank=s.verified_bank();c=s.config()
        self.assertEqual(len([r for r in bank if r['stage']=='pilot']),50)
        self.assertEqual(sum(sum(1 for r in bank if r['stage']=='pilot' and m['caps'][r['genre']]) for m in c['models'].values()),380)
        self.assertTrue(all(r['split']=='train' for r in bank if r['stage']=='pilot'))

    def test_yield_boundary_and_pending_requests(self):
        self.assertEqual(s.pilot_decision(20,19,30),'pilot_pending')
        self.assertEqual(s.pilot_decision(20,20,19),'hold_low_yield')
        self.assertEqual(s.pilot_decision(20,20,20),'pass')

    def test_observed_second_roots_reduce_new_call_count(self):
        self.assertEqual(s.tranche_size(60,100,40,20),30)
        self.assertEqual(s.tranche_size(120,100,40,20),50)
        self.assertEqual(s.tranche_size(60,20,40,20),20)

    def test_gpt4o_role_prevents_new_paid_work(self):
        self.assertEqual(s.role('gpt4o'),'historical_diagnostic_only')
        bank=s.verified_bank();c=s.config()
        with tempfile.TemporaryDirectory() as temp,patch.object(s,'ROOT',Path(temp)):
            with self.assertRaisesRegex(ValueError,'diagnostic-only'):
                s.prepare_job('new','gpt4o',[bank[0]],c)

    def test_cap_blocks_preparation_before_any_api_call(self):
        bank=s.verified_bank();c=s.config();key='terra'
        briefs=[r for r in bank if r['genre']=='fiction']
        c['models'][key]['caps']['fiction']=9
        with tempfile.TemporaryDirectory() as temp,patch.object(s,'ROOT',Path(temp)):
            with self.assertRaisesRegex(ValueError,'cap exceeded'):
                s.prepare_job('synthetic',key,briefs,c)
            self.assertFalse(list(Path(temp).rglob('job.json')))

    def test_exact_prompt_and_disjoint_reservations(self):
        bank=s.verified_bank();c=s.config();brief=next(r for r in bank if r['genre']=='fiction')
        with tempfile.TemporaryDirectory() as temp,patch.object(s,'ROOT',Path(temp)):
            path=s.prepare_job('pilot','terra',[brief],c)
            request=s.rw.read_json(path.parent/'payload.json')[0]
            self.assertEqual(request['body']['input'],brief['prompt'])
            self.assertEqual(request['body']['model'],c['models']['terra']['model'])
            with self.assertRaisesRegex(ValueError,'already reserved'):
                s.prepare_job('another','terra',[brief],c)


if __name__=='__main__':unittest.main()
