"""Canonical prompt extraction and review gates, without model/API execution."""
import json
import unittest
import tempfile
from pathlib import Path
from prose_detector.generation.brief_documents import digest, load_bank, parse_document
from prose_detector.common.paths import REPO_ROOT


class BriefDocumentTests(unittest.TestCase):
    def document(self, prompt, status='draft', approved_hash=None):
        metadata={'assignment_id':'test:one','status':status,'approved_prompt_sha256':approved_hash}
        return '# Notes not sent to a model\n\n```brief\n'+json.dumps(metadata)+'\n```\n\n```prompt\n'+prompt+'\n```\n'

    def test_exact_prompt_is_extracted_without_metadata_or_wrapper(self):
        prompt='Write a letter.\n\nKeep this source text exactly.'
        result=parse_document(self.document(prompt).replace('\n','\r\n'),'fixture.md')[0]
        self.assertEqual(result['prompt'],prompt)
        self.assertEqual(result['prompt_sha256'],digest(prompt))

    def test_edits_invalidate_approval(self):
        original='Write a poem about frost.'
        approved=self.document(original,'approved',digest(original))
        self.assertEqual(parse_document(approved,'fixture.md')[0]['status'],'approved')
        with self.assertRaisesRegex(ValueError,'Approval'):
            parse_document(approved.replace('about frost.','about sunlight.'),'fixture.md')

    def test_incomplete_document_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'malformed'):
            parse_document(self.document('Write a report.').removesuffix('```\n'),'fixture.md')

    def test_actual_review_packet_matches_manifest_and_drafts_cannot_run(self):
        config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text(encoding='utf-8'))
        manifest={r['assignment_id']:r for r in map(json.loads,(REPO_ROOT/config['assignment_index']).read_text(encoding='utf-8').splitlines())}
        preview=load_bank(include_drafts=True)
        self.assertEqual(len(preview),config['briefs_prepared'])
        for row in preview:
            self.assertEqual(row['prompt_sha256'],manifest[row['assignment_id']]['brief_sha256'])
            self.assertEqual(row['source_document'],manifest[row['assignment_id']]['source_document'])
            if row['assignment_id'] in config['preview_assignment_order']:
                self.assertEqual(row['split'],'train')
        self.assertEqual(len(load_bank(require_complete=True)),800)
        # A newly edited/unapproved document cannot silently enter API input.
        sample=preview[0]
        metadata={k:v for k,v in sample.items() if k not in {'prompt','prompt_sha256','source_document','source_document_sha256','canonicalization'}}
        metadata.update(status='draft',approved_prompt_sha256=None)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'batch-01.md'
            path.write_text('```brief\n'+json.dumps(metadata)+'\n```\n\n```prompt\n'+sample['prompt']+'\n```\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Unapproved'):
                load_bank(Path(folder))
            with self.assertRaisesRegex(ValueError,'complete brief bank'):
                load_bank(Path(folder),include_drafts=True,require_complete=True)


if __name__=='__main__':
    unittest.main()
