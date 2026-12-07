import unittest
from prose_detector.review.extraction_capacity import windows


def sentences(lengths):
    return ' '.join(' '.join(['word']*(n-1)+['end.']) for n in lengths)


class CapacityTests(unittest.TestCase):
    def test_two_disjoint_windows_and_source_offsets(self):
        text = sentences([100]*25)
        spans = windows(text, 1000)
        self.assertEqual(len(spans), 2)
        self.assertEqual([s['actual_words'] for s in spans], [1000,1000])
        self.assertLessEqual(spans[0]['character_offsets'][1], spans[1]['character_offsets'][0])
        for s in spans:
            a,b=s['character_offsets']
            self.assertEqual(len(text[a:b].split()),s['actual_words'])

    def test_capacity_optimizes_count_before_nominal_closeness(self):
        spans=windows(sentences([100]*18),1000)
        self.assertEqual([s['actual_words'] for s in spans],[900,900])

    def test_human_style_981_is_one_nominal_long_view(self):
        spans=windows(sentences([981]),1000)
        self.assertEqual(len(spans),1)
        self.assertEqual(spans[0]['actual_words'],981)

    def test_out_of_band_does_not_get_mislabelled(self):
        self.assertEqual(windows(sentences([179]),200),[])
        self.assertEqual(windows(sentences([221]),200),[])

    def test_cannot_use_unfinished_tail_as_sentence(self):
        self.assertEqual(windows(' '.join(['word']*200),200),[])

    def test_max_two_even_for_a_very_long_work(self):
        self.assertEqual(len(windows(sentences([100]*50),200)),2)


if __name__=='__main__': unittest.main()
