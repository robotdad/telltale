"""Prepare an allowlisted, reviewed generated-only bundle; never publish it."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from prose_detector.common.paths import REPO_ROOT
from prose_detector.provenance.index_collection import rows
from prose_detector.provenance.separate_generated_holdout import provenance_gaps

FIELDS = ('generation_id','parent_excerpt_id','source_ref','label','genre','planned_split','family','requested_model','reported_model_ids','actual_model_verified','model_identity_evidence','transport','prompt','prompt_sha256','prompt_template_id','generation_settings','text','raw_text_sha256','outcome')


def public_record(record, review):
    if record.get('label')!='generated' or record.get('outcome')!='prose_candidate':
        raise ValueError('Only generated prose candidates can be exported')
    gaps=provenance_gaps(record)
    if gaps:raise ValueError('Incomplete provenance: '+', '.join(gaps))
    for flag in ('output_safe_to_share','prompt_safe_to_share'):
        if review.get(flag) is not True:
            raise ValueError('Missing publication review: '+flag)
    if not record.get('prompt'):
        raise ValueError('Exact recorded prompt is missing')
    for text_key, hash_key in [('text','raw_text_sha256'),('prompt','prompt_sha256')]:
        actual=hashlib.sha256(record[text_key].encode()).hexdigest()
        if actual!=record.get(hash_key) or review.get(hash_key)!=actual:
            raise ValueError('Content/review hash mismatch: '+text_key)
    if not record.get('requested_model'):
        raise ValueError('Missing model identifier')
    return {key:record[key] for key in FIELDS if key in record}


def export(records, reviews, destination):
    if destination.exists():raise ValueError('Refusing to overwrite an export')
    by_id={r['generation_id']:r for r in records}
    if len(by_id)!=len(records):raise ValueError('Duplicate generation ID')
    if len({r['generation_id'] for r in reviews})!=len(reviews):raise ValueError('Duplicate review ID')
    # Validate the entire requested export before writing any output.
    result=[public_record(by_id[r['generation_id']],r) for r in reviews]
    if not result:raise ValueError('No reviewed records selected')
    destination.mkdir(parents=True)
    output=destination/'generated.jsonl'
    output.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in result),encoding='utf-8')
    # Include implementation and prompt templates, never data/config payloads.
    source_files = list((REPO_ROOT/'prose_detector').rglob('*.py')) + [REPO_ROOT/'prose_detector/commands.json',REPO_ROOT/'pyproject.toml',REPO_ROOT/'datasets/generated/README.md']
    source_hashes = {}
    for source in source_files:
        relative=source.relative_to(REPO_ROOT)
        target=destination/'reproduction'/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
        source_hashes[relative.as_posix()]=hashlib.sha256(target.read_bytes()).hexdigest()
    manifest={'status':'local_staging_not_published','records':len(result),'human_records':0,'generated_jsonl_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'format_version':1,'reproduction_source_sha256':source_hashes,'note':'Source snapshot includes generation scripts/templates; model/runtime weights and private configuration are not included.'}
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--records',type=Path,required=True)
    p.add_argument('--reviews',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(export(rows(a.records),rows(a.reviews),a.out),indent=2))


if __name__=='__main__':main()
