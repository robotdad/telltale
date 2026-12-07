"""Publication boundaries and exact reconstruction, using invented text only."""
import json
from pathlib import Path
import tempfile
import unittest

from prose_detector.generation.mixed_text import assemble, prompt
from prose_detector.provenance.release_data import (
    export_mixed, reconstruct_mixed, reconstruct_generated, reconstruct_anchors,
    reconstruct_fixed, sha, slice_checked, write,
)
from prose_detector.provenance.release_audit import text_fields
from prose_detector.provenance.clean_results import report


class ReleaseDataTests(unittest.TestCase):
    def fixture(self, condition):
        anchor = dict(unit_id='fixture-anchor', genre='fiction', split='development', group='fixture-group',
                      text='PRIVATE ANCHOR SENTINEL', before='PRIVATE BEFORE SENTINEL', after='PRIVATE AFTER SENTINEL',
                      source_ref='https://example.org/fixture', document_id='fixture-document',
                      decoded_text_sha256=sha('decoded fixture'),
                      offsets={'anchor': [30, 53], 'before': [0, 23], 'after': [60, 82]})
        anchor['text_sha256'] = sha(anchor['text'])
        mixed = assemble(anchor, condition, 'Invented generated continuation.')
        row = mixed | dict(id='mixed:fixture', kind='mixed', parent_unit_id=anchor['unit_id'],
                           generator='exact-fixture-model-v1', genre='fiction', split='development')
        review = dict(id=row['id'], requested_model=row['generator'], text_sha256=row['text_sha256'],
                      prompt_sha256=sha(prompt(anchor, condition)), output_safe_to_share=True, copying_reviewed=True)
        return anchor, row, review

    def test_all_conditions_export_no_human_text_and_reconstruct_exactly(self):
        for condition in ('append', 'prepend', 'infill'):
            with self.subTest(condition=condition):
                anchor, row, review = self.fixture(condition)
                row['private_request'] = 'DO NOT EXPORT REQUEST'
                output = export_mixed([row], [anchor], [review])
                encoded = json.dumps(output)
                self.assertNotIn('PRIVATE', encoded)
                self.assertNotIn('DO NOT EXPORT', encoded)
                self.assertEqual(reconstruct_mixed(output, [anchor])[0]['text'], row['text'])

    def test_missing_copying_clearance_and_stale_review_rejected(self):
        anchor, row, review = self.fixture('append')
        for change in ({'copying_reviewed': False}, {'output_safe_to_share': False}, {'text_sha256': '0'*64},
                       {'prompt_sha256': '0'*64}, {'requested_model': 'family-only'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                export_mixed([row], [anchor], [review | change])

    def test_changed_human_or_missing_spans_rejected(self):
        anchor, row, review = self.fixture('infill')
        with self.assertRaises(ValueError):
            export_mixed([row], [anchor | {'before': 'changed'}], [review])
        with self.assertRaises(ValueError):
            export_mixed([row | {'spans': row['spans'][:-1]}], [anchor], [review])

    def test_reconstruction_rejects_changed_generated_text(self):
        anchor, row, review = self.fixture('prepend')
        output = export_mixed([row], [anchor], [review])
        output[0]['parts'][0]['text'] += 'changed'
        with self.assertRaises(ValueError):
            reconstruct_mixed(output, [anchor])

    def test_generated_parent_and_nested_view_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = 'prefix\nGenerated fixture.\nend'
            path = Path(folder)/'parent.txt'; path.write_bytes(parent.encode())
            text = 'Generated fixture.'
            record = dict(unit_id='fixture', parent_sha256=sha(parent), character_offsets=[7,25], sha256=sha(text),
                          views=[dict(segment_text_offsets=[0,9], sha256=sha('Generated'))])
            result = reconstruct_generated([record], {sha(parent): str(path)})
            self.assertEqual(result[0]['views'][0]['text'], 'Generated')
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                reconstruct_generated([record], {sha(parent): str(path)})

    def test_decoded_anchor_crlf_and_unicode_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            text = 'Before\r\nAn invented λ anchor\r\nAfter'
            path = Path(folder)/'source.txt'; path.write_bytes(text.encode())
            a, b = text.index('An'), text.index('\r\nAfter')
            record = dict(unit_id='fixture', document_id='source', decoded_text_sha256=sha(text),
                          text_sha256=sha(text[a:b]), offsets={'before':[0,a], 'anchor':[a,b], 'after':[b,len(text)]})
            self.assertEqual(reconstruct_anchors([record], {'source':str(path)})[0]['text'], text[a:b])
            record['decoded_text_sha256'] = '0'*64
            with self.assertRaises(ValueError):
                reconstruct_anchors([record], {'source':str(path)})

    def test_fixed_prior_parent_rebuilt_from_raw_oanc_without_private_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'raw.txt'; raw = b'header\nAlpha  beta.\nfooter'; path.write_bytes(raw)
            parent = 'Alpha beta.'
            import hashlib
            record = dict(excerpt_id='fixture', source_artifact='study://fixture', source_sha256=hashlib.sha256(raw).hexdigest(),
                          source_id='oanc', source_segment_sha256=sha(parent), selected_text_sha256=sha(parent), variants=[],
                          locator=dict(kind='prior_length_view', source_coordinates={'parent_variants':[{'source_offsets_decoded_chars':[7,19]}]},
                                       parent_text_sha256=sha(parent),view_offsets=[0,len(parent)]))
            self.assertEqual(reconstruct_fixed([record],{'study://fixture':str(path)})[0]['selected_text'],parent)

    def test_no_overwrite_and_invalid_coordinates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'output.jsonl'
            write(path, [{'fixture':True}])
            with self.assertRaises(FileExistsError):
                write(path, [])
        with self.assertRaises(ValueError):
            slice_checked('abc', [-1,2], sha('ab'))

    def test_fixed_csv_preserves_nul_and_ignores_unused_partial_tail(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'raw.csv'
            raw = b'id,text\n42,"Alpha\x00 beta."\n43,"incomplete'
            path.write_bytes(raw)
            text = 'Alpha\x00 beta.'
            import hashlib
            record = dict(excerpt_id='fixture', source_artifact='study://csv', source_sha256=hashlib.sha256(raw).hexdigest(),
                          authors=['blogger-id:42'], source_segment_sha256=sha(text), selected_text_sha256=sha(text), variants=[],
                          locator=dict(kind='csv_record_chars',record_number_1based=1,field='text',offsets=[0,len(text)]))
            self.assertEqual(reconstruct_fixed([record],{'study://csv':str(path)})[0]['text'],text)

    def test_fixed_pdr_reconstructs_inline_tags_without_private_paragraphs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'raw.html'; raw = b'<p>An in<i>line</i> &amp; phrase.</p>'; path.write_bytes(raw)
            text = 'An inline & phrase.'
            import hashlib
            record = dict(excerpt_id='fixture', source_artifact='study://pdr', source_sha256=hashlib.sha256(raw).hexdigest(),
                          source_id='pdr',source_segment_sha256=sha(text), selected_text_sha256=sha(text), variants=[],
                          locator=dict(kind='prior_length_view',source_coordinates={'raw_paragraph_byte_ranges':[[0,len(raw)]],
                                       'parent_variants':[{'segment_text_offsets':[0,len(text)]}]},
                                       parent_text_sha256=sha(text),view_offsets=[0,len(text)]))
            self.assertEqual(reconstruct_fixed([record],{'study://pdr':str(path)})[0]['text'],text)

    def test_inventory_findings_never_echo_source(self):
        result = list(text_fields({'nested':{'text':'PRIVATE SENTINEL '*30}}))
        self.assertNotIn('PRIVATE',json.dumps(result))
        self.assertEqual(result[0]['pointer'],'/nested/text')

    def test_clean_report_is_repeatable_and_contains_no_source_examples(self):
        self.assertEqual(report(),report())
        self.assertIn('14/834',report())


if __name__ == '__main__':
    unittest.main()
