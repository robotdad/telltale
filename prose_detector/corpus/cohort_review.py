"""Recorded passage-level decisions after reading every candidate passage."""
import json
from collections import Counter
from prose_detector.experiments.contemporary import RUN

EXCLUSIONS = {
    '07521f0ea1537fd1': 'Anonymous author; cannot establish independent author group',
    '3395559c88b370bc': 'Gettysburg Address quotation, not contemporary prose by listed author',
    'cbed7cd8c9aac5be': 'Embedded reference numbers and ligature/layout treatment need separate extraction audit',
    'ee36937d3f421c87': 'Reader letter; columnist metadata does not identify passage author',
    '2271ad55b041235f': 'Chatterbox attribution in passage differs from listed author; unresolved quotation/byline',
    '90c7f525288336ff': 'Institutional byline; individual author unresolved',
    'f9e1b7e52d8969e5': 'Poetry with collapsed line boundaries and fused words; outside prose scope',
}


def main():
    rows = json.loads((RUN / 'candidate-manifest.json').read_text(encoding='utf-8'))
    accepted, audit = [], []
    for r in rows:
        reason = EXCLUSIONS.get(r['passage'])
        audit.append({'passage': r['passage'], 'decision': 'exclude' if reason else 'accept exploratory',
            'reason': reason or 'Read complete passage: coherent prose, intact sentence boundaries, no obvious OCR corruption; distributed author/date evidence retained',
            'reviewer': 'assistant passage review, 2026-12-04',
            'limitations': 'No independent original-page comparison; embedded quotations retained; source-authored text not quality label'})
        if not reason:
            r['work'] = r['document_id']
            r['audit_status'] = 'accepted for exploratory cohort'
            accepted.append(r)
    # Preserve original assignments: exclusions must not reshuffle the test partition.
    (RUN / 'passage-audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    manifest = RUN / 'human-manifest.json'
    if manifest.exists():
        raise RuntimeError('Frozen manifest already exists')
    manifest.write_text(json.dumps(accepted, indent=2), encoding='utf-8')
    print(json.dumps({'accepted': len(accepted), 'excluded': len(EXCLUSIONS),
                      'splits': dict(Counter(r['split'] for r in accepted))}))


if __name__ == '__main__':
    main()
