import unittest
from unittest.mock import patch
from prose_detector.review import validate_mixed as v


class ValidationCacheTest(unittest.TestCase):
    def test_scheduler_change_can_reuse_identical_algorithm_results(self):
        old={'algorithm.py':'same','prose_detector/review/validate_mixed.py':'old'}
        with patch.object(v,'implementation',return_value={'algorithm.py':'same','prose_detector/review/validate_mixed.py':'new'}):
            self.assertTrue(v.algorithms_match(old))

    def test_changed_algorithm_blocks_reuse(self):
        with patch.object(v,'implementation',return_value={'algorithm.py':'new'}):
            self.assertFalse(v.algorithms_match({'algorithm.py':'old'}))


if __name__=='__main__':unittest.main()
