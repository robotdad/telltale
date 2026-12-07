import unittest
from prose_detector.common.prose_view import prose_view


class ProseView(unittest.TestCase):
    def test_heading_removed_with_reversible_offsets(self):
        raw = '# Title\n\nFirst paragraph.\n\n## Section\nSecond paragraph.'
        clean, removals = prose_view(raw)
        self.assertEqual(clean, 'First paragraph.\n\nSecond paragraph.')
        for r in removals:
            self.assertEqual(raw[r['start']:r['end']], r['text'])

    def test_plain_opening_and_inline_hash_preserved(self):
        raw = 'An ordinary opening\n\nA paragraph about #tags and a number # 3.'
        self.assertEqual(prose_view(raw), (raw, []))

    def test_plain_title_is_not_guessed(self):
        raw = 'A possible title\n\nOr perhaps an ordinary short paragraph.'
        self.assertEqual(prose_view(raw), (raw, []))


if __name__ == '__main__':unittest.main()
