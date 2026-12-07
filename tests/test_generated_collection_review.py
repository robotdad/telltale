import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from prose_detector.review import generated_collection as gc
from prose_detector.generation.api_batches import save_matrix


class FullReviewTests(unittest.TestCase):
    def test_report_reader_lock_retries_without_repeating_inference(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            target=root/'results.jsonl'
            source=root/'results.jsonl.tmp'
            target.write_text('old')
            source.write_text('new')
            original=Path.replace
            calls=[]
            def replace(path,destination):
                calls.append(1)
                if len(calls)==1:
                    raise PermissionError('synthetic report-reader lock')
                return original(path,destination)
            with patch.object(Path,'replace',replace),patch.object(gc.time,'sleep'):
                gc.replace_report(source,target)
            self.assertEqual(target.read_text(),'new')
            self.assertEqual(len(calls),2)

    def row(self, ident, genre='fiction', words=800):
        return {'review_id': ident, 'genre': genre, 'words': words, 'outcome': 'response_with_text'}

    def result(self, form='yes', confidence=.8, fidelity='yes'):
        return {'status': 'reviewed', 'answers': {'form': {'choice': form, 'confidence': confidence},
                'assignment': {'choice': 'yes'}, 'complete_work': {'choice': 'yes'},
                'packet_fidelity': {'choice': fidelity, 'confidence': .1}}}

    def test_no_fidelity_filter_in_group_counts(self):
        rows = [self.row('a'), self.row('b', words=150)]
        results = {'a': self.result(fidelity='no'), 'b': self.result(form='partial')}
        g = gc.make_group(rows, results, 3)
        self.assertEqual(g['returned'], 2)
        self.assertEqual(g['reviewed'], 2)
        self.assertEqual(g['missing_generation'], 1)
        self.assertEqual(g['form'], {'yes': 1, 'partial': 1})
        self.assertEqual(g['at_least_words']['500'], 1)

    def test_absent_model_genre_is_not_a_zero_word_sample(self):
        group = gc.make_group([], {}, 100)
        self.assertIsNone(group['words'])
        self.assertEqual(group['missing_generation'], 100)
        self.assertEqual(group['reviewed'], 0)

    def test_spots_use_form_uncertainty_and_never_fidelity(self):
        rows = [self.row('a'), self.row('b'), self.row('c')]
        results = {'a': self.result(confidence=.99, fidelity='no'),
                   'b': self.result(form='no', confidence=.8),
                   'c': self.result(form='partial', confidence=.2)}
        self.assertEqual(gc.select_spots(rows, results)[0]['review_id'], 'c')
        self.assertEqual(gc.select_spots(rows, results, excluded={'c'})[0]['review_id'], 'b')

    def test_spot_budget_one_per_genre_max_six(self):
        rows = [self.row(str(i), g) for i, g in enumerate(gc.GENRES)]
        results = {r['review_id']: self.result() for r in rows}
        self.assertEqual(len(gc.select_spots(rows, results)), 6)

    def test_only_one_supervisor_can_own_polling(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(gc, 'PRIVATE', Path(temp)):
            with gc.supervisor_lock():
                with self.assertRaisesRegex(RuntimeError, 'already running'):
                    with gc.supervisor_lock():
                        self.fail('Second owner acquired the review supervisor')

    def test_median_confidence_retains_precision(self):
        group = gc.make_group([self.row('a')], {'a': self.result(confidence=.96)}, 1)
        self.assertEqual(group['form_confidence_median'], .96)

    def test_matrix_atomic_replace_retries_preserving_prior_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'matrix.jsonl'
            path.write_text('{"old": true}\n')
            original = Path.replace
            calls = []
            def replace(source, target):
                calls.append(1)
                if len(calls) == 1:
                    self.assertIn('old', path.read_text())
                    raise OSError(22, 'synthetic transient file lock')
                return original(source, target)
            with patch.object(Path, 'replace', replace), patch('prose_detector.generation.api_batches.time.sleep'):
                save_matrix(path, [{'new': True}])
            self.assertEqual(json.loads(path.read_text()), {'new': True})
            self.assertEqual(len(calls), 2)


if __name__ == '__main__':
    unittest.main()
