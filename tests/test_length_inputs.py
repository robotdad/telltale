"""Long-text coverage and checkpoint-policy checks without loading model weights."""
import unittest
from prose_detector.training.train_study import ModelArm, input_policy, normalized_window, policy_from_receipt, require_token_lengths


class FakeTokenizer:
    def __init__(self):
        self.padded = False
        self.truncation = None

    def __call__(self, texts, padding, truncation):
        self.truncation = truncation
        return {'input_ids': [[0] + list(range(len(t.split()))) + [1] for t in texts]}

    def pad(self, encoded, padding, return_tensors):
        self.padded = True
        class Batch(dict):
            def to(self, device):
                return self
        return Batch(encoded)


class LengthInputs(unittest.TestCase):
    def arm(self, limit=4096, words=None):
        arm = ModelArm.__new__(ModelArm)
        arm.name = 'encoder'
        arm.token_limit = limit
        arm.input_policy = input_policy(words,limit)
        arm.tokenizer = FakeTokenizer()
        return arm

    def test_full_passage_retains_tail(self):
        text = 'word ' * 999 + 'TAIL'
        arm = self.arm()
        prepared = arm.texts([{'text':text}])[0]
        self.assertEqual(len(prepared.split()),1000)
        self.assertTrue(prepared.endswith('TAIL'))
        inputs = arm.tokenize([prepared])
        self.assertEqual(len(inputs['input_ids'][0]),1002)
        self.assertIs(arm.tokenizer.truncation,False)

    def test_over_budget_fails_before_padding(self):
        arm = self.arm(limit=512)
        with self.assertRaisesRegex(ValueError,'no text was truncated'):
            arm.tokenize(['word ' * 1000])
        self.assertFalse(arm.tokenizer.padded)

    def test_explicit_window_and_insufficient_input(self):
        self.assertEqual(len(normalized_window('word '*1000,500).split()),500)
        with self.assertRaises(ValueError):normalized_window('word '*200,500)
        with self.assertRaises(ValueError):normalized_window('word',0)

    def test_policy_roundtrip_and_legacy(self):
        policy = input_policy(None,4096)
        self.assertEqual(policy_from_receipt({'input_policy':policy}),policy)
        legacy = policy_from_receipt({'window_words':150,'max_tokens':384})
        self.assertEqual(legacy['window_words'],150)
        self.assertEqual(legacy['max_tokens'],384)
        with self.assertRaises(ValueError):
            policy_from_receipt({'input_policy':dict(policy,overflow='truncate')})

    def test_native_schema_tokens_count_toward_budget(self):
        # Native preprocessing measures both text and classification schema.
        require_token_lengths([512],512,'decision')
        with self.assertRaises(ValueError):require_token_lengths([513],512,'decision')


if __name__ == '__main__':unittest.main()
