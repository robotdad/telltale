import unittest
from prose_detector.corpus.prepare_essay_length_candidates import gap_policy, approximate_variants


class EssayLengths(unittest.TestCase):
    def test_illustration_and_caption_can_be_omitted(self):
        self.assertEqual(gap_policy('<figure><img src="x"/><figcaption>Source caption</figcaption></figure>'), (True, 1))

    def test_missing_prose_is_not_bridged(self):
        for gap in ['<blockquote><p>A historic quotation.</p></blockquote>', '<p>Missing essay prose.</p>', '<h2>A heading</h2>', '<div>Unaccounted prose</div>', '<figure><img>']:
            self.assertFalse(gap_policy(gap)[0])

    def test_approximate_981_words_is_long_sample(self):
        text = ' '.join(['word.'] * 981)
        spans = approximate_variants(text)
        self.assertEqual([v['actual_words'] for v in spans], [200, 500, 981])
        self.assertEqual(spans[-1]['text'], text)

    def test_too_short_does_not_become_long_sample(self):
        self.assertIsNone(approximate_variants(' '.join(['word.'] * 899), require_long_source=True))

    def test_generation_below_nominal_band_is_measured_not_rejected(self):
        spans = approximate_variants(' '.join(['word.'] * 897))
        self.assertEqual(spans[-1]['actual_words'],897)
        self.assertFalse(spans[-1]['within_nominal_band'])

    def test_long_sentence_is_flagged_not_rejected(self):
        text = ' '.join(['word'] * 250) + '. ' + 'word. ' * 750
        spans = approximate_variants(text)
        self.assertEqual(spans[0]['actual_words'],250)
        self.assertFalse(spans[0]['within_nominal_band'])


if __name__ == '__main__':
    unittest.main()
