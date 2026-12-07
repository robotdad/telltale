import unittest
from prose_detector.common.comparison_normalization import whitespace, typography, without_bracket_citations

class NormalizationTests(unittest.TestCase):
    def test_whitespace_preserves_words_and_punctuation(self):
        original='“Wait!”\n\nShe said.\t[ 12 ]  — yes.'
        self.assertEqual(whitespace(original).split(),original.split())
        self.assertNotIn('\n',whitespace(original))
    def test_typography_is_idempotent(self):
        original='“ﬁne”—**bold**, *Latin*… 10–12.'
        normalized=typography(original)
        self.assertEqual(normalized,'"fine"-bold, Latin... 10-12.')
        self.assertEqual(typography(normalized),normalized)
    def test_citation_sensitivity_retains_real_numbers(self):
        self.assertEqual(without_bracket_citations('In 1998 [ 1 2 ] at 3.5 mg [4, 7-9], [expletive].'), 'In 1998 at 3.5 mg , [expletive].')

if __name__=='__main__':unittest.main()
