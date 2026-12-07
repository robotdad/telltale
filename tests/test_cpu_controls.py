from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec('sklearn'), 'CPU baseline environment required')
class CPUControlsTest(unittest.TestCase):
    def test_weights_equalize_models_with_unequal_counts(self):
        from prose_detector.experiments.cpu_controls import weights
        rows = [dict(label=y, genre=g, source=m) for y,g,m in [
            (0,'essay','A'), (0,'essay','B'), (0,'poem','C'),
            (1,'essay','X'), (1,'essay','X'), (1,'essay','Y'), (1,'poem','Y')]]
        w = weights(rows)
        self.assertAlmostEqual(sum(w[:3]),sum(w[3:]))
        self.assertAlmostEqual(w[3]+w[4],w[5])
        self.assertAlmostEqual(sum(w[:2]),sum(w[3:6]))
        self.assertAlmostEqual(w.mean(),1)

    def test_ablation_and_decision_counts(self):
        from prose_detector.experiments.cpu_controls import metrics, normalize, numeric
        text = '## Ａ title\r\n\r\nMore prose.'
        self.assertEqual(normalize(text),'A title More prose.')
        self.assertGreater(numeric(text)[2],numeric(normalize(text))[2])
        self.assertGreater(numeric(text)[9],numeric(normalize(text))[9])
        m = metrics([dict(label=y,predicted=p) for y,p in [(0,0),(0,1),(1,1),(1,1),(1,0)]])
        self.assertEqual((m['false_positives'],m['true_positives']),(1,2))
        self.assertAlmostEqual(m['balanced_accuracy'],(.5+2/3)/2)
