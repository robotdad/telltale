import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from prose_detector.corpus.collect_fixed_plan import prose_spans,sha,html_paragraphs,render_bnc_poem
from prose_detector.corpus.freeze_fixed_collection import review_gate
from prose_detector.corpus.review_fixed_collection import FLAGS
from prose_detector.corpus.select_fixed_collection import identity,canonical_work
from prose_detector.corpus.validate_fixed_collection import Reconstructor,subset_sum

class CollectionSafetyTests(unittest.TestCase):
    def row(self):
        return {'excerpt_id':'x','text':'An intact letter.','variants':[]}
    def review(self):
        return {'valid':True,'text_sha256':sha('An intact letter.'),'version':'test','model_blob_sha256':'model',
                'review':{f:False for f in FLAGS}}
    def test_flagged_text_cannot_be_frozen_without_adjudication(self):
        review=self.review();review['review']['unit_boundary_problem']=True
        with self.assertRaises(ValueError):review_gate([self.row()],{'x':review},{})
    def test_adjudication_is_bound_to_exact_text(self):
        decision={'accepted':True,'selected_text_sha256':sha('different')}
        with self.assertRaises(ValueError):review_gate([self.row()],{'x':self.review()},{'x':decision})
    def test_rejected_text_cannot_be_frozen_even_if_model_clear(self):
        decision={'accepted':False,'selected_text_sha256':sha('An intact letter.')}
        with self.assertRaises(ValueError):review_gate([self.row()],{'x':self.review()},{'x':decision})
    def test_unknown_blogger_ids_stay_distinct(self):
        self.assertNotEqual(identity('blogger-id:123'),identity('blogger-id:456'))
    def test_same_bnc_work_is_not_two_independent_documents(self):
        one={'source_id':'bnc','genre':'fiction','allocation_cell':'bnc','document_id':'bnc:A','publication':'A Novel','work_id':'a'}
        two={**one,'document_id':'bnc:B','work_id':'b'}
        self.assertEqual(canonical_work(one),canonical_work(two))
    def test_omitted_html_p_end_tags_preserve_coordinates(self):
        source='<p>First paragraph.<P>Second paragraph.'
        matches=html_paragraphs(source)
        self.assertEqual([m.group() for m in matches],['<p>First paragraph.','<P>Second paragraph.'])
        self.assertEqual(source[matches[1].start():matches[1].end()],matches[1].group())
    def test_poetry_retains_stanzas_and_lines(self):
        import xml.etree.ElementTree as ET
        div=ET.fromstring('<div><head>Title</head><lg><lg><l>First</l><l>Second</l></lg><lg><l>Third</l></lg></lg></div>')
        self.assertEqual(render_bnc_poem(div),'Title\n\nFirst\nSecond\n\nThird')
    def test_tampered_raw_source_fails_reconstruction(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'source.txt';path.write_text('Source text.',encoding='utf-8')
            row={'source_artifact':'private://fixture','source_sha256':sha('Changed text.'),
                 'locator':{'kind':'decoded_chars','encoding':'utf-8','offsets':[0,12]}}
            with patch('prose_detector.corpus.validate_fixed_collection.resolve_path',return_value=path):
                with self.assertRaisesRegex(ValueError,'hash mismatch'):Reconstructor().reconstruct(row)
    def test_group_assignment_does_not_split_a_group_for_arithmetic(self):
        with self.assertRaises(ValueError):subset_sum([('author-a',5),('author-b',5)],3)
    def test_crlf_short_dialogue_remains_contiguous_prose(self):
        paragraph=('This is ordinary narrative with enough content to be a complete sentence. '*30).strip()
        source='A TITLE\r\n\r\n'+paragraph+'\r\n\r\n"No."\r\n\r\n'+'\r\n\r\n'.join([paragraph]*5)
        self.assertTrue(any('"No."' in source[a:b] for a,b in prose_spans(source)))

if __name__=='__main__':unittest.main()
