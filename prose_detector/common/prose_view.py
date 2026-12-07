"""Class-independent removal of explicit Markdown headings; raw text untouched."""
import re


def prose_view(text):
    kept = []
    removed = []
    offset = 0
    for line in text.splitlines(keepends=True):
        if re.match(r'^ {0,3}#{1,6}\s+\S', line):
            removed.append({'start':offset,'end':offset+len(line),'text':line,'reason':'explicit Markdown heading'})
        else:
            kept.append(line)
        offset += len(line)
    return ''.join(kept).strip(), removed
