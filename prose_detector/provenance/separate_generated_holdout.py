"""Preserve incomplete generated records privately, outside the repository."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA, STUDY_ROOT

HOLDOUT_ROOT=REPO_ROOT.parent.parent/'projects/literary-harness/generated-ad-hoc-holdout-v1'


def digest(value):
    return hashlib.sha256(value if isinstance(value,bytes) else value.encode('utf-8')).hexdigest()


def read_rows(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8-sig').splitlines() if s.strip()]


def payload(records):
    return ''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records).encode('utf-8')


def provenance_gaps(record):
    """A saved requested model is sufficient; do not demand returned IDs."""
    gaps=[]
    if not record.get('requested_model'):gaps.append('missing_requested_model')
    for key,hashed in [('prompt','prompt_sha256'),('text','raw_text_sha256')]:
        if not isinstance(record.get(key),str) or not record[key]:gaps.append('missing_exact_'+key)
        elif digest(record[key])!=record.get(hashed):gaps.append(key+'_hash_mismatch')
    if not record.get('raw_artifact') or not record.get('artifact_sha256'):
        gaps.append('missing_original_artifact_reference')
    return gaps


def preserve_gaps(records, root=HOLDOUT_ROOT):
    root=Path(root).resolve()
    if root.is_relative_to(REPO_ROOT.resolve()):
        raise ValueError('Ad hoc holdout must be outside this repository')
    good=[];bad=[]
    for r in records:
        gaps=provenance_gaps(r)
        if gaps:bad.append({**r,'ad_hoc_holdout':{'version':1,'gaps':gaps,'known_generated':True,
                       'allowed_use':'private_ad_hoc_diagnostics_only','training_allowed':False,
                       'formal_benchmark_allowed':False,'publication_allowed':False}})
        else:good.append(r)
    if bad:
        root.mkdir(parents=True,exist_ok=True)
        target=root/'generated.jsonl'
        existing={r['generation_id']:r for r in read_rows(target)} if target.exists() else {}
        for r in bad:
            ident=r['generation_id']
            if ident in existing and existing[ident]!=r:raise ValueError('Holdout record changed: '+ident)
            existing[ident]=r
        content=payload([existing[k] for k in sorted(existing)])
        temp=target.with_suffix('.jsonl.tmp');temp.write_bytes(content);temp.replace(target)
    return good,bad


def separate(root=HOLDOUT_ROOT):
    root=Path(root).resolve()
    if root.is_relative_to(REPO_ROOT.resolve()):raise ValueError('Holdout must be outside repository')
    index=REPO_ROOT/'data/usage/length-v1-generations.jsonl'
    candidates=LOCAL_DATA/'generation/generated-release-candidates.jsonl'
    index_receipt=REPO_ROOT/'data/usage/length-v1-index-receipt.json'
    originals={'generation-index.jsonl':index.read_bytes(),'release-candidates.jsonl':candidates.read_bytes(),
               'index-receipt.json':index_receipt.read_bytes()}
    for name in ('audit.json','reuse-matrix.jsonl','current-model-audit.json','current-model-matrix.jsonl'):
        p=REPO_ROOT/'data/generation-plan/fixed-human-1000-v1'/name
        if p.exists():originals['planning-'+name]=p.read_bytes()
    records=read_rows(candidates)
    # Preserve all original bytes before changing any active manifest.
    backup=root/'migration-backup';backup.mkdir(parents=True,exist_ok=True)
    for name,raw in originals.items():
        p=backup/name
        if not p.exists():p.write_bytes(raw)
    good,bad=preserve_gaps(records,root)
    for record in good:verify_saved_capture(record)
    bad_ids={r['generation_id'] for r in bad}
    retained=[r for r in read_rows(index) if r['generation_id'] not in bad_ids]
    for r in retained:
        if r['outcome']=='prose_candidate' and not r.get('recorded_prompt_available'):
            raise ValueError('Incomplete sample would remain in tracked index')
    for p,content in [(index,payload(retained)),(candidates,payload(good))]:
        temp=p.with_suffix('.jsonl.tmp');temp.write_bytes(content);temp.replace(p)
    report=json.loads(index_receipt.read_text(encoding='utf-8'))
    report.update(generation_outcomes=dict(Counter(r['outcome'] for r in retained)),
                  prose_candidates_with_recorded_prompt=len(good),generated_release_candidates=len(good),
                  incomplete_prose_preserved_in_external_ad_hoc_holdout=len(read_rows(root/'generated.jsonl')) if (root/'generated.jsonl').exists() else 0)
    index_receipt.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    receipt_path=REPO_ROOT/'data/usage/generated-ad-hoc-holdout-migration.json'
    # Idempotent re-runs preserve the original migration receipt.
    if bad or not receipt_path.exists():
        receipt={'schema_version':1,'date':'2026-12-05','reason':'User requires complete request provenance for active repository samples',
                 'identity_policy':'Exact saved requested model and matching response are sufficient; returned model ID not required',
                 'moved_prose_records':len(bad),'by_family':dict(Counter(r['family'] for r in bad)),
                 'gap_counts':dict(Counter(g for r in bad for g in r['ad_hoc_holdout']['gaps'])),
                 'active_prose_candidates':len(good),'active_outcomes':len(retained),
                 'private_holdout':'External projects/literary-harness/generated-ad-hoc-holdout-v1; no per-sample holdout records tracked',
                 'holdout_sha256':digest((root/'generated.jsonl').read_bytes()) if bad else None,
                 'original_backups_sha256':{n:digest((backup/n).read_bytes()) for n in originals},
                 'raw_originals_preserved':True,'history_rewritten':False,'training_started':False}
        receipt_path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    receipt=json.loads(receipt_path.read_text(encoding='utf-8'))
    receipt['active_saved_request_and_output_checks_passed']=len(good)
    receipt_path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    return receipt


def verify_saved_capture(record):
    """Verify legacy request and output bytes without demanding returned IDs."""
    reference=record['raw_artifact']
    if not reference.startswith('study://'):raise ValueError('Unexpected legacy artifact root')
    path=(STUDY_ROOT/reference.removeprefix('study://')).resolve()
    if not path.is_relative_to(STUDY_ROOT.resolve()):raise ValueError('Artifact outside study')
    raw=path.read_bytes();sample=json.loads(raw.decode('utf-8-sig'))
    if digest(raw)!=record['artifact_sha256'] or sample['text']!=record['text']:
        raise ValueError('Original generation bytes differ')
    if provenance_gaps(record):raise ValueError('Incomplete active record')
    attempt=sample.get('attempt',1)
    if record['transport']=='codex-cli':
        job=STUDY_ROOT/'experiments/length-v1/generation-v1/openai-cli'/record['family']/sample['id']/f'attempt-{attempt}'
    elif record['transport']=='claude-cli':
        job=path.parent if attempt==1 else path.parent/f'attempt-{attempt}'
    else:raise ValueError('No saved request transport')
    request=json.loads((job/'request.json').read_text(encoding='utf-8-sig'))
    if request['prompt']!=record['prompt'] or request['model']!=record['requested_model'] or sample['requested_model']!=request['model']:
        raise ValueError('Saved request does not support model/prompt provenance')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--holdout',type=Path,default=HOLDOUT_ROOT)
    print(json.dumps(separate(parser.parse_args().holdout),indent=2))


if __name__=='__main__':main()
