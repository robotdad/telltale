"""Describe one-shot Sol/Terra pilot outputs; never retry or approve prose."""
import hashlib
import json
from prose_detector.common.storage import ROOT
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants


def main():
    folder = ROOT / 'experiments/length-v1'
    briefs = {r['id']: r for r in (json.loads(l) for l in
        (folder / 'pilot-briefs.jsonl').read_text(encoding='utf-8').splitlines())}
    report = []
    variant_rows = []
    packet = ['# Initial Sol/Terra length pilot', '',
        'Four shared briefs, one attempt per model, no retries or detector feedback.',
        'Assistant review found all eight broadly on topic and in form; this is not detector accuracy or independent human validation.',
        'Lengths are approximate: nearest sentence boundary to 200, 500 and 1,000 words. A +/-10% band is diagnostic, not a rejection rule. Terra science at 981 words qualifies unchanged.',
        'Model identifiers are the requested agent models. Sampling temperature and service checkpoint digest were not exposed.', '']
    for family in ('sol', 'terra'):
        path = folder / f'pilot-{family}.jsonl'
        rows = [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines()]
        assert len(rows) == len(briefs) and {r['id'] for r in rows} == set(briefs)
        for row in rows:
            text = row['text']
            words = text.split()
            packet.extend([f"## {family}: {row['id']} ({len(words)} words)", '',
                '**Brief:** ' + briefs[row['id']]['brief'], '', text, ''])
            spans = approximate_variants(text)
            variants = ([{'target_words': v['target_words'], 'actual_words': v['actual_words'],
                'available': True} for v in spans] if spans else [])
            variant_rows.append({'id': row['id'], 'generator': family,
                'length_policy': 'nearest sentence end; +/-10% is diagnostic, not rejection',
                'variants': spans, 'generation_unchanged': True})
            report.append({'id': row['id'], 'generator': family, 'words': len(words),
                'sha256': hashlib.sha256(text.encode()).hexdigest(), 'variants': variants,
                'semantic_review_file': f'pilot-{family}-review.jsonl'})
    out = folder / 'pilot-length-audit-v2.json'
    out.write_text(json.dumps(report, indent=2), encoding='utf-8')
    (folder / 'pilot-reading-packet.md').write_text('\n'.join(packet), encoding='utf-8')
    (folder / 'pilot-length-variants-v2.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in variant_rows), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
