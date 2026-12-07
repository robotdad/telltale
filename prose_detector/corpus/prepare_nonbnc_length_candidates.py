"""Bounded longer-span extraction from already acquired OANC/PDR documents.

Candidates retain old author/work partitions but require expanded-span review.
No source text is modified and no candidate is declared training-ready.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from prose_detector.common.passage_boundaries import sentence_end
from prose_detector.corpus.select_pdr_passages import gap_safe
from prose_detector.common.storage import ROOT, check


def digest(data):
    return hashlib.sha256(data).hexdigest()


def variants(text, begin=0):
    words = list(re.finditer(r'\S+', text))
    while begin and begin < len(words) and not sentence_end(words[begin-1].group()):
        begin += 1
    if len(words) - begin < 1000:
        return None
    result = []
    for target in (200, 500, 1000):
        end = begin + target
        while end < len(words) and not sentence_end(words[end-1].group()):
            end += 1
        if end - begin > target + 100 or not sentence_end(words[end-1].group()):
            return None
        startchar, endchar = words[begin].start(), words[end-1].end()
        raw = text[startchar:endchar]
        normalized = ' '.join(raw.split())
        result.append({'target_words': target, 'actual_words': end-begin,
            'text': normalized, 'raw_text': raw,
            'source_offsets_decoded_chars': [startchar, endchar],
            'sha256': digest(normalized.encode())})
    assert result[2]['text'].startswith(result[1]['text'])
    assert result[1]['text'].startswith(result[0]['text'])
    return result


def main():
    check(30*1024**2, 'corpus')
    humans = [json.loads(line) for line in (ROOT/'experiments/substantive-v3/frozen/humans.jsonl').read_text(encoding='utf-8').splitlines()]
    documents = {}
    for row in humans:
        if row['source'] not in {'OANC', 'OANC-ICIC', 'PDR'}:
            continue
        if row['document_id'] in documents:
            assert documents[row['document_id']]['split'] == row['split']
        documents.setdefault(row['document_id'], row)
    candidates = []; skipped = Counter(); per_source = Counter()
    for document, parent in sorted(documents.items()):
        per_source[parent['source']] += 1
        source = Path(parent['source_path']); raw = source.read_bytes()
        assert digest(raw) == parent['source_sha256'], document
        options = []
        if parent['source'] == 'PDR':
            extraction = Path(parent['extraction_file'])
            data = json.loads(extraction.read_text(encoding='utf-8'))
            segments = []
            for paragraph in data['paragraphs']:
                assert raw[paragraph['raw_byte_start']:paragraph['raw_byte_end']].decode(data['charset']) == paragraph['html']
                if not segments or not gap_safe(raw[segments[-1][-1]['raw_byte_end']:paragraph['raw_byte_start']].decode(data['charset'])):
                    segments.append([])
                segments[-1].append(paragraph)
            for segment in segments:
                text = ' '.join(p['text'] for p in segment)
                spans = variants(text)
                if spans:
                    for span in spans:
                        span['segment_text_offsets'] = span.pop('source_offsets_decoded_chars')
                    options.append((spans, {'extraction_file': str(extraction),
                        'segment_paragraph_ids': [p['paragraph_id'] for p in segment],
                        'raw_paragraph_byte_ranges': [[p['raw_byte_start'],p['raw_byte_end']] for p in segment]}))
        else:
            text = raw.decode('utf-8-sig'); word_count = len(text.split())
            # Prefer the previously selected interior start, then two bounded alternatives.
            offset = parent['source_offsets_decoded_chars'][0]
            starts = [len(text[:offset].split()), int(word_count*.10), 0]
            for begin in dict.fromkeys(starts):
                spans = variants(text, begin)
                if spans:
                    options.append((spans, {}))
        if not options:
            skipped[parent['source'] + ':no_contiguous_1000_words'] += 1
            continue
        chosen = None
        for spans, metadata in options:
            if not re.search(r'\ufffd|https?://|click here|all rights reserved', spans[-1]['text'], re.I):
                chosen = spans, metadata
                break
        if chosen is None:
            skipped[parent['source'] + ':mechanical_artifact_screen'] += 1
            continue
        spans, metadata = chosen
        candidate = {key: parent[key] for key in ['document_id', 'source', 'publication', 'authors', 'genre', 'split', 'leakage_groups', 'date_evidence', 'rights_evidence', 'source_path', 'source_sha256']}
        candidate.update(metadata)
        candidate.update({'bundle_id': document+':length-v1', 'variants': spans,
            'review_status': 'pending expanded-span review', 'label': None,
            'transformation': 'Whitespace normalization; contiguous source spans; sentence-aligned nested prefixes',
            'screen_flags': {'contains_numeric_citation': bool(re.search(r'\[\d+\]|\b\d{1,2}\b', spans[-1]['text']))}})
        candidates.append(candidate)
    out = ROOT/'experiments/length-v1'; out.mkdir(exist_ok=True)
    with (out/'nonbnc-length-candidates.jsonl').open('x', encoding='utf-8') as stream:
        for row in candidates:
            stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    report = {'candidate_bundles': len(candidates), 'candidate_spans': len(candidates)*3,
        'source_documents_considered': dict(per_source), 'sources': dict(Counter(r['source'] for r in candidates)),
        'genres': dict(Counter(r['genre'] for r in candidates)), 'splits': dict(Counter(r['split'] for r in candidates)),
        'skipped': dict(skipped), 'training_ready': False,
        'remaining_review': ['Expanded text may include quotations, headings, citation debris or old rejected spans',
            'PDR source approval does not authorize treating quoted historic prose as contemporary authorship',
            'Near-duplicate screening and author-cap balancing required before freezing',
            'Long-document eligibility is a selection bias; short correspondence is retained elsewhere']}
    (out/'nonbnc-length-inventory.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
