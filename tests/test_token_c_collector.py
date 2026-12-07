import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from prose_detector.training.collect_token_c import EXPORTER,allowed


class TokenCCollectorTests(unittest.TestCase):
    def test_only_c_result_metadata_is_allowed(self):
        for name in ['token-preflight.json','baseline.json','C/decisions.json','C/epoch-2-operating-points.json','results/diagnostic-C-primary_prose_zero-metrics.json']:self.assertTrue(allowed(name))
        for name in ['train-C.jsonl','C/epoch-1.pt','word-scores.sqlite','../source.json']:self.assertFalse(allowed(name))

    def test_exporter_rejects_token_labels_and_human_text(self):
        for field in ['text','token_ids','token_labels']:
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);(root/'results').mkdir();(root/'results/bad.json').write_text(json.dumps({field:'PRIVATE'}),encoding='utf-8')
                code=EXPORTER.replace('/local/telltale/experiments/ettin-mixed-v3-c',root.as_posix())
                result=subprocess.run([sys.executable,'-c',code],input=b'{}',stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                self.assertNotEqual(result.returncode,0);self.assertNotIn(b'PRIVATE',result.stdout)


if __name__=='__main__':unittest.main()
