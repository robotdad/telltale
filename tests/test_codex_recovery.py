import json
from pathlib import Path
import tempfile
import unittest
from prose_detector.generation.generate_codex_corpus import recover_completed


class RecoveryTests(unittest.TestCase):
    def test_completed_capture_restores_exact_prose(self):
        with tempfile.TemporaryDirectory() as root:
            job=Path(root); dest=job/'sample.json'
            brief={'id':'long-test','bundle_id':'test','genre':'essay','split':'test','brief':'Write an essay.'}
            text='Original prose.\n\nWith its exact formatting.\n'
            (job/'final.txt').write_text(text,encoding='utf-8')
            (job/'request.json').write_text(json.dumps({'brief':brief,'model':'gpt-6-luna','attempt':1,'cli_version':'0.174.0'}))
            (job/'events.jsonl').write_text('{"type":"turn.started"}\n')
            self.assertFalse(recover_completed(job,brief,'luna','gpt-6-luna',dest))
            self.assertFalse(dest.exists())
            (job/'events.jsonl').write_text('{"type":"turn.completed"}\n')
            self.assertTrue(recover_completed(job,brief,'luna','gpt-6-luna',dest))
            self.assertEqual(json.loads(dest.read_text())['text'],text)


if __name__=='__main__':unittest.main()
