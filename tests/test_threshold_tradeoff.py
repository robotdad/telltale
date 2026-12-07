import math
import unittest

from prose_detector.evaluation.threshold_tradeoff import cutoff,metrics,auc


def human(score,status='scored'):
    return dict(kind='human',status=status,document_score=score,group='human')


class ThresholdTradeoffTests(unittest.TestCase):
    def test_zero_budget_is_above_maximum_and_json_safe(self):
        rows=[human(.9),human(.2)]
        point=cutoff(rows,0)
        self.assertEqual(point['cutoff'],math.nextafter(.9,math.inf))
        self.assertEqual(metrics(rows,point['cutoff'])['human_false_flags'],0)

    def test_ties_are_not_split_to_manufacture_a_target_rate(self):
        point=cutoff([human(.9),human(.8),human(.8),human(.1)],.5)
        self.assertEqual(point['human_budget'],2)
        self.assertEqual(point['development_false_flags'],1)
        self.assertGreater(point['cutoff'],.8)

    def test_saturation_can_make_zero_false_flags_an_all_negative_rule(self):
        point=cutoff([human(1),human(.2)],0)
        self.assertTrue(point['all_flags_disabled'])
        self.assertGreater(point['cutoff'],1)

    def test_unsupported_humans_are_excluded_explicitly(self):
        rows=[human(.1),human(None,'unsupported_length')]
        result=metrics(rows,.5)
        self.assertEqual(result['human_documents'],1)
        self.assertEqual(result['unsupported'],1)

    def test_auc_is_tie_aware_and_independent_of_numeric_score_scale(self):
        self.assertEqual(auc([human(.2)],[dict(status='scored',document_score=.8)]),1)
        self.assertEqual(auc([human(.8)],[dict(status='scored',document_score=.8)]),.5)
        self.assertEqual(auc([human(.9)],[dict(status='scored',document_score=.8)]),0)


if __name__=='__main__':unittest.main()
