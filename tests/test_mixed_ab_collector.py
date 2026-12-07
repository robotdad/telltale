import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from prose_detector.training.collect_mixed_ab import allowed,EXPORTER


class MixedABCollectorTests(unittest.TestCase):
    def test_only_result_paths_are_allowed(self):
        for name in ['state.json','A/selected.json','results/diagnostic-A-predictions.jsonl']:self.assertTrue(allowed(name))
        for name in ['train-A.jsonl','A/epoch-1.pt','../secret.json','results/../../secret.json']:self.assertFalse(allowed(name))

    def test_source_text_in_result_is_rejected_before_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'results').mkdir();(root/'results/test.json').write_text(json.dumps(dict(nested=dict(text='PRIVATE SOURCE'))),encoding='utf-8')
            code=EXPORTER.replace('/local/telltale/experiments/ettin-mixed-v3-ab',root.as_posix())
            result=subprocess.run([sys.executable,'-c',code],input=b'{}',stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertNotEqual(result.returncode,0);self.assertNotIn(b'PRIVATE SOURCE',result.stdout)


if __name__=='__main__':unittest.main()
