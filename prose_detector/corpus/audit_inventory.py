"""Parse distributed metadata and prepare a deterministic written-text review queue."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from prose_detector.common.storage import ROOT, check


def main():
    folder = ROOT / 'corpus/oanc'
    rows = [json.loads(line) for line in (folder / 'document-inventory.jsonl').read_text().splitlines()]
    groups = defaultdict(list)
    for r in rows:
        path = Path(r['metadata_path'])
        r['metadata_status'] = 'missing'
        if not path.exists():
            continue
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            r['metadata_status'] = 'parse_error'
            continue
        def values(tag):
            return sorted(set(' '.join(e.itertext()).strip() for e in tree.iter()
                              if e.tag.split('}')[-1] == tag and ' '.join(e.itertext()).strip()))
        r.update(metadata_status='parsed', titles=values('title'), authors=values('author'),
                 subjects=values('subject'), media=values('medium'), publication_dates=values('pubDate'))
        r['publication_years_asserted'] = sorted({int(y) for d in r['publication_dates']
            for y in re.findall(r'\b(?:19|20)\d{2}\b', d)})
        r['metadata_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        if any(m.casefold() in {'written', 'online novel', 'journal', 'book', 'web'} for m in r['media']):
            r['collection_stratum'] = '/'.join(r['archive_member'].split('/')[2:5])
            groups[r['collection_stratum']].append(r)
    # Round-robin avoids a large genre monopolizing the initial review queue.
    queues = {g: sorted(v, key=lambda r: hashlib.sha256(r['document_id'].encode()).hexdigest())
              for g, v in groups.items()}
    selected = []
    technical_count = 0
    while len(selected) < 120 and any(queues.values()):
        progressed = False
        for g in sorted(queues):
            if '/technical/' in g and technical_count >= 24:
                continue
            if queues[g] and len(selected) < 120:
                selected.append(queues[g].pop(0))
                technical_count += int('/technical/' in g)
                progressed = True
        if not progressed:
            break
    check(10 * 1024 ** 2, 'corpus')
    (folder / 'metadata-inventory.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    (folder / 'review-queue.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in selected), encoding='utf-8')
    summary = {'documents': len(rows), 'metadata_status': dict(Counter(r['metadata_status'] for r in rows)),
        'media': dict(Counter(m for r in rows for m in r.get('media', []))),
        'written_collection_counts': {g: len(v) for g, v in sorted(groups.items())},
        'review_queue_collection_counts': dict(Counter(r['collection_stratum'] for r in selected)),
        'review_queue_documents': len(selected),
        'written_documents_missing_author': sum(not r['authors'] for v in groups.values() for r in v),
        'status': 'Metadata assertions only; zero documents approved for training by this script.'}
    (folder / 'audit-summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    excerpts = ['# OANC review queue\n\nPending human/source audit. Excerpts are not approved training passages.\n']
    for r in selected:
        text = Path(r['raw_path']).read_text(encoding='utf-8-sig')
        excerpts.append('\n## ' + r['document_id'] + '\n\n' +
            json.dumps({k: r[k] for k in ('titles', 'authors', 'subjects', 'publication_dates')}) +
            '\n\n' + text[:1800] + '\n')
    (folder / 'review-excerpts.md').write_text('\n'.join(excerpts), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
