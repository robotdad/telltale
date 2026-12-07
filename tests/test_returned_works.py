import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from prose_detector.review import returned_works as rw


class ReturnedWorkTests(unittest.TestCase):
    def test_review_receipts_are_replaced_atomically(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'result.json'
            rw.write_json(path, {'status': 'prior'})
            original = Path.replace
            def replace(source, target):
                self.assertEqual(json.loads(path.read_text())['status'], 'prior')
                self.assertEqual(json.loads(source.read_text())['status'], 'reviewed')
                return original(source, target)
            with patch.object(Path, 'replace', replace):
                rw.write_json(path, {'status': 'reviewed'})
            self.assertEqual(json.loads(path.read_text())['status'], 'reviewed')

    def fixture(self, folder):
        brief = {'assignment_id': 'a', 'prompt': 'Write a letter.', 'prompt_sha256': rw.digest('Write a letter.'),
                 'genre': 'correspondence', 'subform': 'personal', 'split': 'train'}
        row = {'assignment_id': 'a', 'requested_model': 'generator-v1', 'prompt_sha256': brief['prompt_sha256'],
               'text': 'Dear friend,\n\nThank you.', 'text_sha256': rw.digest('Dear friend,\n\nThank you.'),
               'genre': 'correspondence', 'outcome': 'response_with_text'}
        path = folder/'pilot'/'generator'/'outputs.jsonl'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(row)+'\n', encoding='utf-8')
        return brief, row, path

    def test_provenance_join_and_descriptive_length(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            brief, _, _ = self.fixture(root)
            rows, _ = rw.collect(root, {'a': brief}, {'generator': 'generator-v1'})
            self.assertEqual(rows[0]['words'], 4)
            self.assertEqual(rows[0]['paragraphs'], 2)
            self.assertFalse(rows[0]['length_thresholds_only']['200'])

    def test_reject_hash_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            brief, row, path = self.fixture(root)
            row['text'] += ' altered'
            path.write_text(json.dumps(row)+'\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'hash'):
                rw.collect(root, {'a': brief}, {'generator': 'generator-v1'})

    def test_duplicate_shard_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            brief, row, _ = self.fixture(root)
            other = root/'remainder'/'generator'/'outputs.jsonl'
            other.parent.mkdir(parents=True)
            other.write_text(json.dumps(row)+'\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                rw.collect(root, {'a': brief}, {'generator': 'generator-v1'})

    def test_payload_is_full_and_generator_blind(self):
        text = 'full output '*10000
        body = rw.payload({'prompt': 'exact brief', 'requested_model': 'secret-generator'}, text)
        self.assertEqual(body['state'], {'writing_brief': 'exact brief', 'returned_work': text})
        self.assertNotIn('secret-generator', json.dumps(body))

    def valid_response(self):
        answers = {}
        for name, question in rw.QUESTIONS.items():
            options = question['criteria']
            selected = next(iter(options))
            answers[name] = {'type': 'choice', 'choice': selected, 'confidence': .9,
                             'probabilities': {o: int(o == selected) for o in options}}
        return {'model': rw.MODEL, 'answers': answers, 'usage': {'input_tokens': 100, 'output_tokens': 8}}

    def test_missing_and_invalid_probabilities_rejected(self):
        body = self.valid_response()
        rw.validate_response(body)
        body['answers']['form']['probabilities']['yes'] = float('nan')
        with self.assertRaises(ValueError):
            rw.validate_response(body)
        body = self.valid_response()
        del body['answers']['form']
        with self.assertRaises(ValueError):
            rw.validate_response(body)

    def test_completed_review_not_called_again(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(rw, 'PRIVATE', Path(temp)):
            folder = Path(temp)/'items'/'id'
            body = rw.payload({'prompt': 'brief'}, 'response')
            rw.write_json(folder/'request.json', body)
            row = {'review_id': 'id', 'text_sha256': rw.digest('response'), 'prompt_sha256': rw.digest('brief')}
            with patch.object(rw, 'post', return_value=self.valid_response()) as post:
                first = rw.review_one(row, 'synthetic-test-key')
                second = rw.review_one(row, 'synthetic-test-key')
                self.assertEqual(first['status'], 'reviewed')
                self.assertEqual(second, first)
                self.assertEqual(post.call_count, 1)

    def test_ambiguous_attempt_not_replayed(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(rw, 'PRIVATE', Path(temp)):
            folder = Path(temp)/'items'/'id'
            body = rw.payload({'prompt': 'brief'}, 'response')
            rw.write_json(folder/'request.json', body)
            rw.write_json(folder/'started.json', {})
            row = {'review_id': 'id', 'text_sha256': rw.digest('response'), 'prompt_sha256': rw.digest('brief')}
            with patch.object(rw, 'post') as post:
                self.assertEqual(rw.review_one(row, 'synthetic')['status'], 'previous_attempt_requires_inspection')
                post.assert_not_called()


if __name__ == '__main__':
    unittest.main()
