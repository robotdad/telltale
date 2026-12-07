"""Recover modern essay prose across illustrations, with an omission ledger.

Original HTML and old cohorts remain immutable. Omitted prose, block quotes,
headings and tables remain boundaries. Lengths are approximate, sentence-aligned.
"""
from collections import Counter
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from prose_detector.common.passage_boundaries import sentence_end
from prose_detector.common.storage import ROOT, check


class IllustrationGap(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.figure_depth = 0
        self.images = 0
        self.allowed = True

    def handle_starttag(self, tag, attrs):
        if tag == 'figure':
            self.figure_depth += 1
            self.images += 1
        elif not self.figure_depth and tag == 'img':
            self.images += 1
        elif not self.figure_depth and tag in {'blockquote', 'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'ul', 'ol', 'script', 'style'}:
            self.allowed = False

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'figure':
            self.figure_depth -= 1
            if self.figure_depth < 0:
                self.allowed = False

    def handle_data(self, data):
        if not self.figure_depth and data.strip():
            self.allowed = False


def gap_policy(raw):
    parser = IllustrationGap()
    parser.feed(raw)
    parser.close()
    return parser.allowed and parser.figure_depth == 0, parser.images


def approximate_variants(text, require_long_source=False):
    tokens = list(re.finditer(r'\S+', text))
    ends = [i + 1 for i, word in enumerate(tokens) if sentence_end(word.group())]
    if not ends or (require_long_source and max(ends) < 900):
        return None
    result = []
    for target in (200, 500, 1000):
        end = min(ends, key=lambda n: (abs(n-target), n))
        passage = text[:tokens[end-1].end()]
        result.append({'target_words': target, 'actual_words': end,
            'within_nominal_band': .9 * target <= end <= 1.1 * target,
            'text': passage, 'segment_text_offsets': [0, tokens[end-1].end()],
            'sha256': hashlib.sha256(passage.encode()).hexdigest()})
    assert result[-1]['text'].startswith(result[1]['text'])
    assert result[1]['text'].startswith(result[0]['text'])
    return result


def main():
    check(15 * 1024**2, 'corpus')
    folder = ROOT / 'experiments/length-v1'
    humans = [json.loads(l) for l in (ROOT / 'experiments/substantive-v3/frozen/humans.jsonl').read_text(encoding='utf-8').splitlines()]
    documents = {}
    for row in humans:
        if row['source'] == 'PDR':
            documents.setdefault(row['document_id'], row)
    bundles = []
    excluded = Counter()
    boundary_counts = Counter()
    author_counts = Counter()
    for document, parent in sorted(documents.items()):
        extraction = Path(parent['extraction_file'])
        data = json.loads(extraction.read_text(encoding='utf-8'))
        raw = Path(parent['source_path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == parent['source_sha256']
        segments = []
        for paragraph in data['paragraphs']:
            start, end = paragraph['raw_byte_start'], paragraph['raw_byte_end']
            assert raw[start:end].decode(data['charset']) == paragraph['html']
            gap = None
            allowed = False
            if segments:
                previous = segments[-1]['paragraphs'][-1]
                gap_start = previous['raw_byte_end']
                allowed, images = gap_policy(raw[gap_start:start].decode(data['charset']))
                boundary_counts['allowed_illustration_gap' if allowed and images else 'allowed_empty_gap' if allowed else 'blocked_prose_or_structure'] += 1
                if allowed and images:
                    gap = {'raw_byte_start': gap_start, 'raw_byte_end': start,
                        'sha256': hashlib.sha256(raw[gap_start:start]).hexdigest(),
                        'reason': 'Illustrations and captions omitted; surrounding essay prose retained in order'}
            if not allowed:
                segments.append({'paragraphs': [], 'omissions': []})
            segments[-1]['paragraphs'].append(paragraph)
            if gap:
                segments[-1]['omissions'].append(gap)
        options = []
        for segment in segments:
            text = ' '.join(p['text'] for p in segment['paragraphs'])
            spans = approximate_variants(text, require_long_source=True)
            if spans:
                options.append((spans, segment))
        if not options:
            excluded['no_sentence_aligned_900_to_1100_word_span'] += 1
            continue
        names = [' '.join(a.casefold().split()) for a in parent['authors']]
        if any(author_counts[a] >= 5 for a in names):
            excluded['five_documents_per_author_cap'] += 1
            continue
        spans, segment = options[0]
        entry = {k: parent[k] for k in ['document_id', 'source', 'publication', 'authors', 'genre', 'split', 'leakage_groups', 'date_evidence', 'rights_evidence', 'source_path', 'source_sha256']}
        entry.update({'bundle_id': document + ':essay-length-v2', 'extraction_file': str(extraction),
            'variants': spans, 'segment_paragraph_ids': [p['paragraph_id'] for p in segment['paragraphs']],
            'raw_paragraph_byte_ranges': [[p['raw_byte_start'], p['raw_byte_end']] for p in segment['paragraphs']],
            'omissions': segment['omissions'], 'length_policy': 'nearest sentence end; +/-10% is diagnostic, not rejection',
            'review_status': 'pending expanded-span review', 'label': None,
            'transformation': 'Original extracted paragraphs in order; whitespace-normalized; illustrations/captions omitted with byte ledger; no omitted prose bridged'})
        bundles.append(entry)
        author_counts.update(names)
    path = folder / 'essay-length-candidates-v2.jsonl'
    with path.open('x', encoding='utf-8') as stream:
        for row in bundles:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    report = {'documents_considered': len(documents), 'essay_bundles': len(bundles),
        'variants': 3 * len(bundles), 'named_authors': len(author_counts),
        'splits': dict(Counter(r['split'] for r in bundles)), 'excluded': dict(excluded),
        'gaps': dict(boundary_counts), 'training_started': False, 'training_ready': False,
        'word_ranges': {str(t): [min(v['actual_words'] for r in bundles for v in r['variants'] if v['target_words']==t), max(v['actual_words'] for r in bundles for v in r['variants'] if v['target_words']==t)] for t in (200,500,1000)} if bundles else {},
        'remaining': ['Expanded prose review, prior rejection overlap and duplicate checks', 'Single-publication cultural/history essay bias remains', 'Inline historic quotations retain their context and require annotation']}
    (folder / 'essay-length-inventory-v2.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
