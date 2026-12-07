import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from prose_detector.generation import close_collection as close
from prose_detector.generation.freeze_generated import DuplicateIndex


class CloseoutTest(unittest.TestCase):
    def test_shorter_copied_passage_in_either_order(self):
        original = ' '.join('sample'+str(i) for i in range(120))
        excerpt = ' '.join(original.split()[10:55])
        for first,second in ((original,excerpt),(excerpt,original)):
            index = DuplicateIndex()
            self.assertIsNone(index.admit('a',first))
            self.assertEqual(index.admit('b',second),'a')
            self.assertIsNone(index.admit('c','completely different'))

    def test_ambiguous_regular_call_cannot_be_issued_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            task = (Path(directory),{'custom_id':'one','exact_request_body':{'model':'saved'}},'unused')
            with patch.object(close.api,'http',side_effect=RuntimeError('network_error')) as http:
                with self.assertRaises(RuntimeError):
                    close.direct_one(task)
                with self.assertRaises(FileExistsError):
                    close.direct_one(task)
                self.assertEqual(http.call_count,1)
