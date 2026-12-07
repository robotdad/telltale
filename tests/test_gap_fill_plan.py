import unittest
from prose_detector.generation.plan_gap_fill import build,QUOTAS,GENRES


class PlanTests(unittest.TestCase):
    def test_caps_and_pilot_reconcile_without_treating_pending_models_as_failures(self):
        deficits=dict(zip(GENRES[:4],(3,0,200,17)))
        fixture={'audited_at':'synthetic','human_freeze_manifest_sha256':'frozen',
                 'models':[{'model_key':m,'requested_model':m,'returned_works':n} for m,n in [('complete',800),('luna',0),('opus',12)]],
                 'groups':[{'model_key':'complete','genre':g,'view_capacity':{'1000':QUOTAS[g]-d}} for g,d in deficits.items()]}
        p=build(fixture)
        self.assertEqual(p['known_long_passage_deficit'],220)
        self.assertEqual(p['known_mathematical_minimum_new_works'],111)
        self.assertEqual(p['known_first_pass_work_cap'],230)
        self.assertEqual(p['known_pilot_requests_included_in_cap'],40)
        self.assertEqual(sum(p['known_caps_by_genre'].values()),230)
        self.assertEqual(p['known_caps_by_genre']['journalism_reportage'],200)
        for m in p['models']:
            if m['model_key'] in ('luna','opus'):
                self.assertEqual(m['additional_requests_released'],0)
                self.assertEqual(m['status'],'await_original_800_results')
            else:
                for g,n in m['long_passage_deficit'].items():
                    self.assertGreaterEqual(m['new_complete_work_first_pass_caps'][g],n)
                    self.assertLessEqual(m['pilot_requests_included_in_caps'][g],m['new_complete_work_first_pass_caps'][g])


if __name__=='__main__':unittest.main()
