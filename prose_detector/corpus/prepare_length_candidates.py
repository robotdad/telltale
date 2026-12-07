"""Extract pending-review nested BNC spans from existing cohort documents.

This is the first source arm, not a representative or training-ready cohort.
One bundle per document; existing author/work split is inherited unchanged.
"""
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter

from prose_detector.corpus.select_bnc_passages import segments
from prose_detector.common.storage import ROOT, check


def main():
    check(30 * 1024**2, 'corpus')
    frozen = ROOT / 'experiments/substantive-v3/frozen/humans.jsonl'
    humans = [json.loads(line) for line in frozen.read_text(encoding='utf-8').splitlines()]
    inventory = {r['document_id']: r for r in (
        json.loads(line) for line in (ROOT / 'corpus/bnc/document-inventory.jsonl').read_text(encoding='utf-8').splitlines())}
    documents = {}
    for row in humans:
        if row['source'] == 'BNC':
            if row['document_id'] in documents:
                assert documents[row['document_id']]['split'] == row['split']
            documents.setdefault(row['document_id'], row)
    bundles = []
    unavailable = []
    with zipfile.ZipFile(ROOT / 'corpus/bnc/2554.zip') as archive:
        for document, parent in sorted(documents.items()):
            meta = inventory[document]
            raw = archive.read(meta['archive_member'])
            assert hashlib.sha256(raw).hexdigest() == meta['raw_sha256']
            body = ET.fromstring(raw).find('wtext')
            available = [] if body is None else list(segments(body))
            eligible = [s for s in available if sum(len(t.split()) for _, t in s) >= 1000]
            if not eligible:
                unavailable.append(document)
                continue
            # Deterministic selection independent of any detector or generator.
            segment = min(eligible, key=lambda s: hashlib.sha256((document + str(s[0][0])).encode()).hexdigest())
            spans = []
            for target in (200, 500, 1000):
                words = 0
                selected = []
                for sid, text in segment:
                    selected.append((sid, text))
                    words += len(text.split())
                    if words >= target:
                        break
                text = ' '.join(t for _, t in selected)
                spans.append({'target_words': target, 'actual_words': words,
                    'text': text, 'sentence_ids_inclusive': [selected[0][0], selected[-1][0]],
                    'sha256': hashlib.sha256(text.encode()).hexdigest()})
            assert spans[2]['text'].startswith(spans[1]['text'])
            assert spans[1]['text'].startswith(spans[0]['text'])
            bundles.append({'bundle_id': document + ':length-v1', 'document_id': document,
                'source': 'BNC', 'archive_member': meta['archive_member'], 'source_sha256': meta['raw_sha256'],
                'authors': parent['authors'], 'genre': parent['genre'], 'split': parent['split'],
                'leakage_groups': parent['leakage_groups'], 'date_evidence': parent['date_evidence'],
                'rights_evidence': parent.get('rights_evidence', meta['rights_notice']), 'review_status': 'pending expanded-span review',
                'variants': spans})
    out = ROOT / 'experiments/length-v1'
    out.mkdir(exist_ok=True)
    destination = out / 'bnc-length-candidates.jsonl'
    with destination.open('x', encoding='utf-8') as stream:
        for row in bundles:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    report = {'reviewed_cohort_bnc_documents': len(documents), 'candidate_bundles': len(bundles),
        'candidate_spans': 3 * len(bundles), 'genres': dict(Counter(r['genre'] for r in bundles)),
        'no_contiguous_1000_word_segment': len(unavailable), 'training_ready': False,
        'limitations': ['BNC source arm only; other sources still required',
            'Expanded spans need review; short-passage approval does not extend to surrounding text',
            'One document is not necessarily one independent author',
            'Nested variants must never be counted as independent examples or split across partitions',
            'Existing short-span rejections and duplicate checks must be reapplied before admission']}
    (out / 'bnc-length-inventory.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
