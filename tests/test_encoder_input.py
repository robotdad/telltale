import unittest

from prose_detector.models.encoder_input import canonical_text, tokenize_views


class EncoderInputTests(unittest.TestCase):
    def test_layout_invariance(self):
        expected = 'Title One line. Next line!'
        for text in ['# Title\n\nOne line.\r\nNext line!', '  ＃ Title\tOne line. Next\u00a0line!',
                     'Title One line. Next line!', 'Title\nOne line.\u2028Next line!']:
            self.assertEqual(canonical_text(text), expected)
            self.assertEqual(canonical_text(canonical_text(text)), expected)

    def test_tokenizer_receives_text_only_and_keeps_attached_hashes(self):
        events = []
        def tokenizer(texts, **kwargs):
            events.append((texts, kwargs))
            return {'input_ids': [[1]]}
        result = tokenize_views(tokenizer, ['One\n\n## C# and #12.'])
        self.assertEqual(events, [(['One C# and #12.'], dict(truncation=False,padding=False))])
        self.assertEqual(result, {'input_ids': [[1]]})
