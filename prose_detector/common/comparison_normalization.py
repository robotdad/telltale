"""Explicit class-independent comparison transformations; originals stay immutable."""
import re
import unicodedata

def whitespace(text):
    return ' '.join(text.split())

def typography(text):
    text=unicodedata.normalize('NFKC',text)
    text=text.translate(str.maketrans({'“':'"','”':'"','‘':"'",'’':"'",'—':'-','–':'-','…':'...'}))
    # Delimiter removal is a sensitivity condition, not an invisible rewrite.
    text=re.sub(r'\*\*([^*\n]+)\*\*',r'\1',text)
    text=re.sub(r'(?<!\w)\*([^*\n]+)\*(?!\w)',r'\1',text)
    return whitespace(text)

def without_bracket_citations(text):
    # Only citation-shaped numeric brackets. Do not delete arbitrary digits,
    # dates, footnote-like numbers embedded in prose, or bracketed words.
    text=re.sub(r'\[\s*\d+(?:(?:\s*[,–-]\s*|\s+)\d+)*\s*\]', ' ', text)
    return whitespace(text)
