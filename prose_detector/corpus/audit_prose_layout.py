"""Trace development prose through the saved source locators. Emit counts only."""
from collections import Counter, defaultdict
import json
import re

from prose_detector.common.paths import LOCAL_DATA
from prose_detector.corpus.collect_fixed_plan import jl, norm, resolve_path, sha
from prose_detector.corpus.validate_fixed_collection import Reconstructor


def source_carrier(reader, row):
    """Return source words with source breaks and the normalized view's start offset."""
    loc = row['locator']
    if loc['kind'] == 'decoded_chars':
        return row['text'], 0
    if loc['kind'] == 'bnc_sentences':
        root = reader.xml(row, loc['archive_member'])
        if loc.get('div_index') is not None:
            root = list(root.iter('div'))[loc['div_index']]
        paragraphs = {s:i for i,p in enumerate(root.iter('p')) for s in p.iter('s')}
        sentences = {s.get('n'):s for s in root.iter('s')}
        parts = []
        previous = None
        for sid in loc['sentence_ids']:
            node = sentences[sid]
            paragraph = paragraphs.get(node)
            parts.append('\n' if parts and paragraph != previous else ' ')
            parts.append(norm(''.join(node.itertext())))
            previous = paragraph
        return ''.join(parts), 0
    if loc['kind'] != 'prior_length_view':
        raise ValueError('Unexpected development locator '+loc['kind'])
    parent = reader.parents[resolve_path(loc['parent_artifact'])][loc['document_id']]
    longest = parent['variants'][-1]
    start = loc['view_offsets'][0]
    if row['source_id']=='oanc':
        a,b = longest['source_offsets_decoded_chars']
        return reader.read(resolve_path(row['source_artifact'])).decode('utf-8-sig')[a:b], start
    extraction = json.loads(reader.read(parent['extraction_file']).decode('utf-8'))
    paragraphs = {p['paragraph_id']:p['text'] for p in extraction['paragraphs']}
    return '\n'.join(norm(paragraphs[i]) for i in parent['segment_paragraph_ids']), start+longest['segment_text_offsets'][0]


def audit():
    rows = jl(LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl')
    prose = [r for r in rows if r['variants']]
    totals, traced = Counter(), defaultdict(Counter)
    reader = Reconstructor()
    for r in prose:
        totals['human_prose_roots'] += 1
        totals['multiline_stored_segments'] += len(r['text'].splitlines()) > 1
        for v in r['variants']:
            a,b = v['segment_text_offsets']
            if norm(r['text'])[a:b] != v['text'] or sha(v['text']) != v['sha256']:
                raise ValueError('Frozen view does not reproduce')
            totals['human_prose_views'] += 1
            totals['multiline_frozen_views'] += len(v['text'].splitlines()) > 1
        if r['split']!='development':
            continue
        if reader.reconstruct(r) != r['text']:
            raise ValueError('Source locator does not reproduce frozen segment')
        carrier, start = source_carrier(reader, r)
        v = next(v for v in r['variants'] if v['target_words']==500)
        start += v['segment_text_offsets'][0]
        flat = norm(carrier)
        if flat[start:start+len(v['text'])] != v['text']:
            raise ValueError('Source proxy differs from exact 500-word view')
        words = list(re.finditer(r'\S+', carrier))
        first = len(flat[:start].split())
        span = carrier[words[first].start():words[first+v['actual_words']-1].end()]
        if norm(span)!=v['text']:
            raise ValueError('Wrong original span')
        counts = traced[r['source_id']]
        counts['checked'] += 1
        counts['source_span_with_line_or_paragraph_break'] += len(span.splitlines())>1
    return dict(totals=totals,development_500_by_source=traced)


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,sort_keys=True))
