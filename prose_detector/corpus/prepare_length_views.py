"""Apply the same approximate sentence-length policy to existing human bundles.

Derived views reference immutable candidate artifacts and never approve labels.
"""
from collections import Counter
import hashlib
import json
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants
from prose_detector.common.storage import ROOT


def main():
    folder = ROOT / 'experiments/length-v1'
    rows = []
    skipped = []
    for filename in ('bnc-length-candidates.jsonl', 'nonbnc-length-candidates.jsonl', 'essay-length-candidates-v2.jsonl'):
        path = folder / filename
        artifact_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        for line in path.read_text(encoding='utf-8').splitlines():
            parent = json.loads(line)
            source = parent['variants'][-1]
            variants = approximate_variants(source['text'])
            if variants is None:
                skipped.append({'bundle_id': parent['bundle_id'], 'reason': 'No sentence boundary in one or more approximate bands; original retained'})
                continue
            rows.append({'bundle_id': parent['bundle_id'], 'document_id': parent['document_id'],
                'source': parent['source'], 'genre': parent['genre'], 'authors': parent['authors'],
                'split': parent['split'], 'leakage_groups': parent['leakage_groups'],
                'parent_artifact': filename, 'parent_artifact_sha256': artifact_sha,
                'parent_text_sha256': hashlib.sha256(source['text'].encode()).hexdigest(),
                'variants': variants, 'label': None, 'review_status': parent['review_status'],
                'offset_reference': 'segment_text_offsets index the longest parent variant text',
                'length_policy': 'nearest sentence end; +/-10% is diagnostic, not rejection'})
    with (folder / 'human-length-views-v3.jsonl').open('x', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    report = {'available_bundles': len(rows), 'genres': dict(Counter(r['genre'] for r in rows)),
        'skipped': skipped, 'training_ready': False,
        'outside_nominal_band': sum(not v['within_nominal_band'] for r in rows for v in r['variants']),
        'word_ranges': {str(t): [min(v['actual_words'] for r in rows for v in r['variants'] if v['target_words']==t), max(v['actual_words'] for r in rows for v in r['variants'] if v['target_words']==t)] for t in (200,500,1000)}}
    (folder / 'human-length-views-inventory-v3.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
