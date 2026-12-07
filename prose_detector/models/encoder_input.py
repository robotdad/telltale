"""Text-only tokenizer boundary for the layout-neutral encoder study."""
import unicodedata


INPUT_POLICY = 'encoder-layout-v2'


def canonical_text(passage: str) -> str:
    """Keep word order and punctuation while discarding whitespace layout and ATX markers."""
    tokens = unicodedata.normalize('NFKC', passage).split()
    # Make standalone heading markers independent of where the source was line-wrapped.
    return ' '.join(t for t in tokens if not (len(t) <= 6 and t.strip('#') == ''))


def tokenize_views(tokenizer, passages):
    """Tokenize only canonical strings. Padding and any long-input aggregation occur downstream."""
    return tokenizer([canonical_text(text) for text in passages], truncation=False, padding=False)
