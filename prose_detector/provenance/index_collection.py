"""Index the existing length-v1 artifacts without changing text or admission."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from prose_detector.common.paths import CONFIG_DIR, LOCAL_DATA, REPO_ROOT, STUDY_ROOT


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding='utf-8-sig').splitlines() if x.strip()]


def write_rows(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in records), encoding='utf-8')


def index(study, metadata_dir, private_dir):
    if private_dir.resolve() == (LOCAL_DATA/"generation").resolve():
        raise RuntimeError("Legacy generation import to the active private pool is retired. Existing outputs are external legacy diagnostics.")
    folder = study/'experiments/length-v1'
    generated = folder/'generation-v1'
    registry = json.loads((REPO_ROOT/'data/source-map.json').read_text(encoding='utf-8'))
    active = {r['id'] for r in registry['human_sources']}
    aliases = {'BNC':'bnc','OANC':'oanc','OANC-ICIC':'oanc-icic','PDR':'pdr'}
    parents, parent_hashes = {}, {}
    humans = rows(folder/'human-length-views-v3.jsonl')
    normalized = rows(generated/'review-v1/comparison-whitespace.jsonl')
    normalized_meta = {(r['source_id'],r['family']):r for r in normalized}
    briefs = {r['id']:r for p in generated.glob('briefs-*.jsonl') for r in rows(p)}
    decisions = json.loads((CONFIG_DIR/'generation_adjudications.json').read_text(encoding='utf-8'))
    human_index, generation_index, candidates = [], [], []
    for human in humans:
        source = aliases[human['source']]
        if source not in active:
            raise ValueError('Unregistered or excluded source: '+source)
        parent_file = folder/human['parent_artifact']
        if parent_file not in parents:
            raw=parent_file.read_bytes()
            parent_hashes[parent_file]=digest(raw)
            parents[parent_file] = {r['bundle_id']:r for r in map(json.loads,raw.decode('utf-8-sig').splitlines()) if r}
        if parent_hashes[parent_file] != human['parent_artifact_sha256']:
            raise ValueError('Parent artifact changed: '+str(parent_file))
        parent = parents[parent_file][human['bundle_id']]
        source_id = 'long-'+digest(human['bundle_id'].encode())[:16]
        variants = []
        for variant in human['variants']:
            if digest(variant['text'].encode()) != variant['sha256']:
                raise ValueError('Human excerpt hash mismatch')
            variants.append({k:v for k,v in variant.items() if k in ('target_words','actual_words','sha256','segment_text_offsets','sentence_ids_inclusive','source_offsets_decoded_chars')})
        coords = {k:parent[k] for k in ('archive_member','segment_paragraph_ids','raw_paragraph_byte_ranges','transformation') if k in parent}
        coords['parent_variants'] = [{k:v for k,v in r.items() if k in ('target_words','sha256','sentence_ids_inclusive','source_offsets_decoded_chars','segment_text_offsets')} for r in parent['variants']]
        n = normalized_meta[(source_id,'human')]
        human_index.append({'schema_version':1,'excerpt_id':source_id,'collection_id':'length-v1','source_id':source,'document_id':human['document_id'],'work_key_status':'document key; bibliographic/edition reconciliation retained separately','author_records':human['authors'],'groups':human['leakage_groups'],'genre_original':human['genre'],'genre_reviewed':n['genre_reviewed'],'planned_split':human['split'],'actual_use':['source_for_brief_preparation','descriptive_review'],'used_for_substantive_training':False,'training_ready':False,'source_quarantined':n['source_quarantined'],'source_sha256':parent.get('source_sha256'),'parent_artifact':'study://'+parent_file.relative_to(study).as_posix(),'parent_artifact_sha256':human['parent_artifact_sha256'],'coordinates':coords,'variants':variants,'derived_view':{'version':'review-v1/whitespace','sha256':n['sha256']},'date_evidence':parent.get('date_evidence')})
    for family in ('sol','terra','luna','opus','sonnet','haiku'):
        paths = (generated/'openai'/family).glob('long-*.json') if family in ('sol','terra','luna') else (generated/'claude'/family).glob('*/sample.json')
        seen = set()
        for path in sorted(paths):
            record = json.loads(path.read_text(encoding='utf-8-sig'))
            ident = record['id'];seen.add(ident)
            excluded = decisions.get(family+':'+ident,{}).get('include_in_comparison') is False
            attempt = record.get('attempt',1)
            transport = record.get('generation_transport','chat-agent' if family in ('sol','terra','luna') else 'claude-cli')
            job = generated/'openai-cli'/family/ident/f'attempt-{attempt}' if transport=='codex-cli' else path.parent if transport=='claude-cli' else None
            if transport=='claude-cli' and attempt>1:
                job=job/f'attempt-{attempt}'
            request_path = job/'request.json' if job else None
            request = json.loads(request_path.read_text(encoding='utf-8-sig')) if request_path and request_path.exists() else {}
            prompt = request.get('prompt')
            if prompt and digest(briefs[ident]['brief'].encode()) != record['brief_sha256']:
                raise ValueError('Brief identity mismatch')
            text_hash = digest(record['text'].encode())
            entry = {'schema_version':1,'generation_id':f'length-v1:{family}:{ident}','parent_excerpt_id':ident,'family':family,'requested_model':record['requested_model'],'reported_model_ids':record.get('resolved_models',[]),'actual_model_verified':record.get('actual_model_verified',False),'model_identity_evidence':'reported CLI identifiers' if record.get('resolved_models') else 'requested identifier only','transport':transport,'attempt':attempt,'outcome':'excluded_non_prose' if excluded else 'prose_candidate','planned_split':record['split'],'genre':record['genre'],'brief_sha256':record['brief_sha256'],'raw_text_sha256':text_hash,'recorded_prompt_available':bool(prompt),'prompt_sha256':digest(prompt.encode()) if prompt else None,'raw_artifact':'study://'+path.relative_to(study).as_posix(),'artifact_sha256':digest(path.read_bytes()),'training_ready':False,'used_for_substantive_training':False}
            generation_index.append(entry)
            if not excluded:
                candidates.append({**entry,'label':'generated','text':record['text'],'prompt':prompt,'prompt_template_id':'length-v1-brief-only-1050' if prompt else None,'generation_settings':{'status':'sampling parameters not exposed/recorded by transport'},'source_ref':ident,'publication_review_required':True})
        for path in sorted((generated/'claude'/family).glob('*/refusal.json')):
            ident=path.parent.name
            if ident in seen:raise ValueError('Both prose and refusal for one request')
            generation_index.append({'schema_version':1,'generation_id':f'length-v1:{family}:{ident}','parent_excerpt_id':ident,'family':family,'outcome':'provider_refusal','raw_artifact':'study://'+path.relative_to(study).as_posix(),'artifact_sha256':digest(path.read_bytes()),'training_ready':False,'used_for_substantive_training':False})
    ids=[r['generation_id'] for r in generation_index]
    if len(ids)!=len(set(ids)) or len(human_index)!=552 or len(generation_index)!=3312:
        raise ValueError('Unexpected inventory cardinality')
    from prose_detector.provenance.separate_generated_holdout import preserve_gaps
    candidates,ad_hoc=preserve_gaps(candidates)
    ad_hoc_ids={r['generation_id'] for r in ad_hoc}
    generation_index=[r for r in generation_index if r['generation_id'] not in ad_hoc_ids]
    write_rows(metadata_dir/'length-v1-humans.jsonl',human_index)
    write_rows(metadata_dir/'length-v1-generations.jsonl',generation_index)
    write_rows(private_dir/'generated-release-candidates.jsonl',candidates)
    report={'collection_id':'length-v1','human_excerpts':len(human_index),'generation_outcomes':dict(Counter(r['outcome'] for r in generation_index)),'prose_candidates_with_recorded_prompt':sum(bool(r['prompt']) for r in candidates),'generated_release_candidates':len(candidates),'approved_for_publication':0,'training_started':False,'source_map_sha256':digest((REPO_ROOT/'data/source-map.json').read_bytes())}
    report['incomplete_prose_preserved_in_external_ad_hoc_holdout']=len(ad_hoc)
    (metadata_dir/'length-v1-index-receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',type=Path,default=STUDY_ROOT)
    parser.add_argument('--metadata-dir',type=Path,default=REPO_ROOT/'data/usage')
    parser.add_argument('--private-dir',type=Path,default=LOCAL_DATA/'generation')
    args=parser.parse_args()
    print(json.dumps(index(args.study,args.metadata_dir,args.private_dir),indent=2))


if __name__=='__main__':main()
