"""No network, GPU or private dataset required."""

import io
import unittest
from unittest.mock import patch

import numpy as np
from prose_detector.inkling import detector as d
from prose_detector.inkling.evaluate import evaluate, read_documents


class TestInkling(unittest.TestCase):
    def test_runs(self):
        x = np.array([True, True, False, True, False])
        self.assertEqual(d.blocks(x).tolist(), [[0, 2], [3, 4]])
        self.assertEqual(d.words("##  Ｃafé\n   tea"), ["Café", "tea"])

    def test_adaptive_does_not_expand_seed(self):
        x = np.r_[np.zeros(32), np.full(16, 5.0), np.zeros(32)]
        cfg = {
            "thresholds": {"8": 4.0, "32": 3.0},
            "limits": {"adaptive2": 1.0, "original": 3.0},
        }
        self.assertFalse(d.candidates(x, cfg, "original").any())
        self.assertTrue(d.candidates(x, cfg, "adaptive2").any())
        scores = np.full(80, -1.0)
        scores[34:45] = 1
        with patch.object(d, "boundary", return_value=scores):
            self.assertEqual(
                d.localize(x, dict(cfg, penalty=0), {}, "adaptive2"), [[34, 45]]
            )

    def test_bad_gold(self):
        text = "word " * 64
        import json

        bad = {"kind": "mixed", "text": text, "ai_spans": [[2, 15], [14, 20]]}
        with self.assertRaises(ValueError):
            list(read_documents(io.StringIO(json.dumps(bad))))

    def test_false_overlap(self):
        class Stub:
            def __init__(self):
                self.cfg = {"limits": {"original": 1.0}}
                self.p = None

            def score_many(self, ws, grouped):
                return [(np.zeros(len(w)), 0) for w in ws]

        truth = np.arange(100) >= 50
        with patch("prose_detector.inkling.evaluate.localize", return_value=[[1, 4]]):
            out = evaluate(Stub(), [(["x"] * 100, truth, "mixed")])
        counts = out["original"]["mixed"]
        self.assertEqual(
            (counts["hits"], counts["alerts"], counts["human_flagged"]), (0, 1, 3)
        )


if __name__ == "__main__":
    unittest.main()
