import unittest
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from prose_detector.backend.collect_run import allowed,EXPORTER


class CollectorPrivacyTests(unittest.TestCase):
    def test_exporter_drops_source_text_and_full_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'full').mkdir()
            (root/'full/model-metrics.json').write_text('{}',encoding='utf-8')
            prediction=dict(id='sample',kind='mixed',status='scored',flagged=False,
                            text='PRIVATE BODY',analysis={'text':'PRIVATE BODY'},highlighted_human_characters=1)
            (root/'full/model.jsonl').write_text(json.dumps(prediction)+'\n',encoding='utf-8')
            script=EXPORTER.replace('/local/telltale/experiments/document-backend-v1',root.as_posix())
            run=subprocess.run([sys.executable,'-c',script],input=b'{}',stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
            self.assertNotIn(b'PRIVATE BODY',run.stdout)
            payload=json.loads(run.stdout)
            errors=json.loads(payload['files']['result-metadata/full/model-errors.jsonl']['text'])
            self.assertNotIn('analysis',errors);self.assertNotIn('text',errors)

    def test_only_result_metadata_is_allowed(self):
        for path in ['mixed-run-state.json','full/progress.json','full/model-metrics.json','result-metadata/full/model-errors.jsonl']:
            self.assertTrue(allowed(path))
        for path in ['documents.jsonl','pilot.jsonl','fixtures.zip','full/model.jsonl','../../credentials.json','/etc/passwd','result-metadata/full/../../documents.jsonl']:
            self.assertFalse(allowed(path))


if __name__=='__main__':unittest.main()
