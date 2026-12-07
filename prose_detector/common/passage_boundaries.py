"""Conservative prose boundaries: avoid treating titles/initials as sentence ends."""
import re

ABBREVIATIONS={'mr.','mrs.','ms.','dr.','prof.','sr.','jr.','st.','rev.','hon.','vs.','e.g.','i.e.','etc.','fig.','no.','vol.'}

def sentence_end(token):
    value=token.rstrip('\"\u201d\x27)').lstrip('([\"\u201c\u2018')
    if not re.search(r'[.!?]$',value):return False
    if value.casefold() in ABBREVIATIONS:return False
    if re.fullmatch(r'(?:[A-Za-z]\.)+',value):return False
    return True

def span_starts_after_boundary(source,start):
    prefix=source[:start].rstrip()
    if not prefix:return True
    return sentence_end(prefix.split()[-1])
