"""Budget checks must fail before a large allocation is attempted."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from prose_detector.common import storage
class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.patch = patch.object(storage, 'ROOT', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_reserve_accounts_for_requested_allocation(self):
        with patch.object(storage.shutil, 'disk_usage', return_value=SimpleNamespace(free=201 * storage.GIB)):
            with self.assertRaisesRegex(RuntimeError, 'reserve'):
                storage.check(2 * storage.GIB)

    def test_corpus_cap(self):
        with patch.object(storage.shutil, 'disk_usage', return_value=SimpleNamespace(free=500 * storage.GIB)):
            with self.assertRaisesRegex(RuntimeError, 'corpus budget'):
                storage.check(3 * storage.GIB, 'corpus')

    def test_total_cap(self):
        with patch.object(storage.shutil, 'disk_usage', return_value=SimpleNamespace(free=500 * storage.GIB)):
            with self.assertRaisesRegex(RuntimeError, 'artifact budget'):
                storage.check((storage.STUDY_GIB_CAP+1) * storage.GIB)

    def test_existing_bytes_count(self):
        (self.root / 'data').write_bytes(b'abc')
        self.assertEqual(storage.usage(self.root), 3)

    def test_private_sources_count_toward_same_budget(self):
        with tempfile.TemporaryDirectory() as other:
            private=Path(other);(private/'sources').mkdir()
            (private/'sources/book').write_bytes(b'abc')
            with patch.object(storage,'STUDY_ROOT',self.root), patch.object(storage,'LOCAL_DATA',private), patch.object(storage.shutil,'disk_usage',return_value=SimpleNamespace(free=500*storage.GIB)):
                result=storage.check()
                self.assertEqual(result['artifact_bytes'],3)
                self.assertEqual(result['corpus_bytes'],3)


if __name__ == '__main__':
    unittest.main()
