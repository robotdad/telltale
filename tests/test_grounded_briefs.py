import unittest
from prose_detector.generation.structured_generation_briefs import evidence_span

class EvidenceTests(unittest.TestCase):
    def test_typography_normalization_preserves_raw_offsets(self):
        source='Before this: Waldeck’s work — drawings of temples — survived.'
        a,b=evidence_span(source,"Waldeck's work - drawings of temples - survived")
        self.assertEqual(source[a:b],'Waldeck’s work — drawings of temples — survived')

    def test_missing_negation_is_not_a_contiguous_quote(self):
        with self.assertRaises(ValueError):
            evidence_span('The treatment did not improve survival.', 'The treatment did improve survival')

    def test_separated_fragments_cannot_be_joined(self):
        with self.assertRaises(ValueError):
            evidence_span('Alice arrived. Several unrelated events occurred. Bob left.', 'Alice arrived Bob left')

if __name__=='__main__':unittest.main()
