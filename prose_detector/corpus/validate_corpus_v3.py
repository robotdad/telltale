"""Check candidate provenance and sampling constraints, without approving labels."""
from prose_detector.common.paths import CONFIG_DIR
from collections import Counter
import hashlib
import json
import argparse
from pathlib import Path
from prose_detector.corpus.build_corpus_v3 import norm, sha
from prose_detector.common.storage import ROOT, check


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-name',default='substantive-v3')
    args=parser.parse_args()
    if Path(args.output_name).name!=args.output_name:raise ValueError('Invalid output name')
    root = ROOT / 'corpus' / args.output_name
    config = json.loads((CONFIG_DIR / 'study_v3.json').read_text())
    rows = [json.loads(line) for line in (root/'review-manifest.jsonl').read_text().splitlines()]
    consumed = []
    for name in ['contemporary-v1/human-manifest.json', 'generalization-v2/frozen-manifest.json']:
        consumed.extend(json.loads((ROOT/'experiments'/name).read_text()))
    blocked = {norm(a) for r in consumed for a in r['author_ids']}
    blocked_docs = {r['document_id'] for r in consumed}
    sources = {}
    intervals = {}
    hashes = set()
    for r in rows:
        assert r['label'] is None and r['split'] is None
        assert not blocked.intersection(r['authors']) and r['document_id'] not in blocked_docs
        path = r['source_path']
        if path not in sources:
            data = Path(path).read_bytes()
            sources[path] = (hashlib.sha256(data).hexdigest(), data.decode('utf-8-sig'))
        digest, text = sources[path]
        assert digest == r['source_sha256']
        start, end = r['source_offsets_decoded_chars']
        assert text[start:end] == r['raw_text']
        assert ' '.join(r['raw_text'].split()) == r['text']
        assert sha(norm(r['text'])) == r['normalized_sha256']
        assert r['normalized_sha256'] not in hashes
        hashes.add(r['normalized_sha256'])
        previous = intervals.setdefault(r['document_id'], [])
        assert all(max(start, a) >= min(end, b) for a, b in previous)
        previous.append((start, end))
    for field, cap in [('author_component', config['maximum_passages_per_author_component']), ('work_id', config['maximum_passages_per_work'])]:
        assert max(Counter(r[field] for r in rows).values()) <= cap
    receipt = {'checked_passages': len(rows), 'checked_source_files': len(sources),
        'integrity_checks_passed': True, 'human_labels_approved': False,
        'remaining': ['Author aliases and dates', 'Passage review', 'Cross-source near duplicates', 'Genre and source coverage'],
        'storage': check()}
    (root/'integrity-receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
