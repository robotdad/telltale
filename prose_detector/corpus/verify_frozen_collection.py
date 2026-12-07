"""Read-only verification of the frozen private corpus and Git metadata."""
import argparse
import json
from pathlib import Path
from prose_detector.corpus.collect_fixed_plan import *
from prose_detector.corpus.validate_fixed_collection import validate_sources,audit_cohort
from prose_detector.corpus.freeze_fixed_collection import review_gate

def verify(public,reconstruct=True):
    manifest=json.loads((public/'freeze.json').read_text(encoding='utf-8'))
    if manifest['status']!='frozen' or manifest['human_count']!=1000:raise ValueError('Not a completed 1000-unit freeze')
    for name,digest in manifest['files'].items():
        if sha((public/name).read_bytes())!=digest:raise ValueError('Tracked freeze file changed: '+name)
    for name,digest in manifest['implementation_sha256'].items():
        if sha((REPO_ROOT/name).read_bytes())!=digest:raise ValueError('Frozen implementation/config changed: '+name)
    path=resolve_path(manifest['private_humans']);private=path.parent
    if sha(resolve_path(manifest['private_selection_pool']).read_bytes())!=manifest['selection_input_pool_sha256']:raise ValueError('Frozen selection input changed')
    for name,field in [('humans.jsonl','private_humans_sha256'),('reviews.private.jsonl','private_review_sha256'),('adjudications.private.jsonl','private_adjudications_sha256')]:
        if sha((private/name).read_bytes())!=manifest[field]:raise ValueError('Private freeze file changed: '+name)
    rows=jl(path);index=jl(public/'human-index.jsonl')
    if {r['excerpt_id'] for r in rows}!={r['excerpt_id'] for r in index}:raise ValueError('Private/public IDs differ')
    if not audit_cohort(rows)['passed']:raise ValueError('Cohort audit failed')
    reviews={r['excerpt_id']:r for r in jl(private/'reviews.private.jsonl')}
    decisions={r['excerpt_id']:r for r in jl(private/'adjudications.private.jsonl')}
    ledger=review_gate(rows,reviews,decisions)
    if ledger!=jl(public/'review-ledger.jsonl'):raise ValueError('Review ledger does not reproduce')
    if reconstruct:
        checks=validate_sources(rows)
        if not all(r['source_reconstruction_passed'] for r in checks):raise ValueError('Source reconstruction failed')
    return {'collection_id':manifest['collection_id'],'verified':True,'human_count':len(rows),
            'source_reconstruction_repeated':reconstruct,'public_private_hashes':'passed','review_gate':'passed','cohort_audit':'passed'}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--collection',type=Path,default=REPO_ROOT/'data/collections'/VERSION)
    args=ap.parse_args();print(json.dumps(verify(args.collection),indent=2))

if __name__=='__main__':main()
