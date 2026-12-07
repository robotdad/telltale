"""Read-only generated inventory audit against the frozen human collection."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
from prose_detector.common.paths import REPO_ROOT,STUDY_ROOT,LOCAL_DATA
from prose_detector.corpus.collect_fixed_plan import jl,sha,write_jl,save_json,resolve_path

FAMILIES=('sol','terra','luna','opus','sonnet','haiku')
MODELS={'sol':'gpt-6.2-sol','terra':'gpt-6.1-terra','luna':'gpt-6-luna','opus':'claude-opus-4-8','sonnet':'claude-sonnet-5','haiku':'claude-haiku-4-5-20251001'}
GENRES={'essays_reviews_memoir':'essays_reviews_memoir_personal_narrative','journalism':'journalism_reportage'}

def audit(out):
    raise RuntimeError("Retired source-matched generation workflow. Use docs/GENERATION-RECORD.md; legacy evidence is archived, not current-plan input.")
    human_root=REPO_ROOT/'data/collections/fixed-human-1000-v1'
    frozen=jl(human_root/'human-index.jsonl')
    labels={r['excerpt_id']:r for r in jl(human_root/'sample-labels.jsonl')}
    humans=[{**r,'genre':labels[r['excerpt_id']]['genre']} for r in frozen]
    old_humans={r['document_id']:r for r in jl(REPO_ROOT/'data/usage/length-v1-humans.jsonl')}
    old_generations=jl(REPO_ROOT/'data/usage/length-v1-generations.jsonl')
    old_by_key={(r['parent_excerpt_id'],r['family']):r for r in old_generations}
    candidates={r['generation_id']:r for r in jl(LOCAL_DATA/'generation/generated-release-candidates.jsonl')}
    briefs={};brief_inputs={}
    for p in (STUDY_ROOT/'experiments/length-v1/generation-v1').glob('briefing-input-*.jsonl'):
        for r in jl(p):
            if r['id'] in brief_inputs:raise ValueError('Duplicate brief input')
            brief_inputs[r['id']]=r
    for p in (STUDY_ROOT/'experiments/length-v1/generation-v1').glob('briefs-*.jsonl'):
        for r in jl(p):
            if r['id'] in briefs:raise ValueError('Duplicate old brief')
            briefs[r['id']]=r
    audit_rows=[];errors=[];artifacts=0
    for human in humans:
        old=old_humans.get(human['document_id'])
        exact=bool(old and old['variants'][-1]['sha256']==human['selected_text_sha256'])
        for family in FAMILIES:
            prior=old_by_key.get((old['excerpt_id'],family)) if exact else None
            row={'human_id':human['excerpt_id'],'human_text_sha256':human['selected_text_sha256'],'genre':human['genre'],
                 'human_source':human['source_id'],'period':human['period'],'split':human['split'],'leakage_group':human['leakage_group'],
                 'family':family,'requested_model':MODELS[family],'target_slot_id':human['excerpt_id']+':'+family,
                 'exact_legacy_human_match':exact,'legacy_human_id':old['excerpt_id'] if exact else None,
                 'legacy_generation_id':prior['generation_id'] if prior else None,'legacy_outcome':prior['outcome'] if prior else None,
                 'legacy_prompt_recorded':False,'model_provenance':'none','content_compatible':False,'provenance_eligible':False,
                 'provider_identity_eligible':False,'controlled_route_eligible':False,
                 'status':'needs_new_generation','blockers':[]}
            if not prior:row['blockers'].append('no_provenance_complete_prior_generation' if exact else 'no_exact_frozen_parent_match')
            elif prior['outcome']!='prose_candidate':row['blockers'].append(prior['outcome'])
            else:
                candidate=candidates[prior['generation_id']]
                path=resolve_path(prior['raw_artifact']);raw=path.read_bytes();record=json.loads(raw.decode('utf-8-sig'))
                artifacts+=1
                if sha(raw)!=prior['artifact_sha256'] or sha(record['text'])!=prior['raw_text_sha256'] or record['text']!=candidate['text']:
                    errors.append({'generation_id':prior['generation_id'],'reason':'raw artifact/text hash mismatch'});continue
                old_brief=briefs[old['excerpt_id']]
                source_hash=sha(brief_inputs[old['excerpt_id']]['source_text'])
                if source_hash!=human['selected_text_sha256']:raise ValueError('Brief input differs from frozen selected text')
                if record['requested_model']!=MODELS[family]:raise ValueError('Unexpected requested model')
                brief_matches=sha(old_brief['brief'])==prior['brief_sha256']==record['brief_sha256']
                genre_matches=GENRES.get(old_brief['genre'],old_brief['genre'])==human['genre']
                row.update(generated_text_sha256=prior['raw_text_sha256'],raw_artifact=prior['raw_artifact'],
                           raw_artifact_sha256=prior['artifact_sha256'],transport=prior['transport'],brief_source_text_sha256=source_hash,
                           legacy_prompt_recorded=bool(candidate['prompt']),brief_sha256=prior['brief_sha256'],
                           prompt_sha256=prior.get('prompt_sha256'),reported_model_ids=prior.get('reported_model_ids',[]),
                           actual_model_verified=prior.get('actual_model_verified',False),
                           content_compatible=brief_matches and genre_matches and not human['natural_length_unit'])
                if not brief_matches:row['blockers'].append('brief_hash_mismatch')
                if not genre_matches:row['blockers'].append('brief_genre_differs_from_frozen_genre')
                if human['natural_length_unit']:row['blockers'].append('legacy_prose_prompt_does_not_match_natural_track')
                if candidate['prompt'] and sha(candidate['prompt'])!=prior['prompt_sha256']:raise ValueError('Prompt hash mismatch')
                ids=prior.get('reported_model_ids',[])
                if len(ids)==1 and ids[0]==record['requested_model']:row['model_provenance']='provider_reported_exact_requested_id'
                elif len(ids)==1:row['model_provenance']='provider_reported_single_different_id'
                elif ids:row['model_provenance']='ambiguous_multiple_reported_ids'
                else:row['model_provenance']='requested_route_only'
                if not candidate['prompt']:row['blockers'].append('exact_prompt_not_recorded')
                evidence={}
                transport=prior['transport'];attempt=record.get('attempt',1)
                if transport=='claude-cli':
                    job=path.parent if attempt==1 else path.parent/f'attempt-{attempt}'
                    response_path=job/'response.json'
                elif transport=='codex-cli':
                    job=STUDY_ROOT/'experiments/length-v1/generation-v1/openai-cli'/family/old['excerpt_id']/f'attempt-{attempt}'
                    response_path=job/'events.jsonl'
                else:job=None;response_path=None
                if job:
                    request_path=job/'request.json';receipt_path=job/'receipt.json'
                    request=json.loads(request_path.read_text(encoding='utf-8-sig'))
                    receipt=json.loads(receipt_path.read_text(encoding='utf-8-sig')) if receipt_path.exists() else {}
                    if request['prompt']!=candidate['prompt'] or request['model']!=record['requested_model'] or (receipt and not receipt.get('success')):
                        raise ValueError('Raw request/receipt does not support sample '+prior['generation_id'])
                    if sha(request['brief']['brief'])!=prior['brief_sha256']:raise ValueError('Request brief mismatch')
                    row['process_receipt_present']=receipt_path.exists()
                    for name,p in [('request',request_path),('receipt',receipt_path),('response',response_path)]:
                        if not p.exists():continue
                        evidence[name]={'artifact':'study://'+p.relative_to(STUDY_ROOT).as_posix(),'sha256':sha(p.read_bytes())}
                    if transport=='claude-cli':
                        response=json.loads(response_path.read_text(encoding='utf-8-sig'))
                        if response.get('result')!=record['text'] or list(response.get('modelUsage',{}))!=ids:
                            raise ValueError('Raw provider response mismatch')
                    else:
                        events=jl(response_path)
                        final=(job/'final.txt').read_text(encoding='utf-8-sig')
                        tool_items=[e['item'].get('type') for e in events if e.get('type')=='item.completed' and e.get('item',{}).get('type') not in {'agent_message','reasoning'}]
                        if final!=record['text'] or not any(e.get('type')=='turn.completed' for e in events) or tool_items:
                            raise ValueError('CLI capture not a clean completed text request')
                        if not receipt and not record.get('recovered_completed_capture'):row['blockers'].append('missing_process_receipt_without_recovery_record')
                        row['model_provenance']='controlled_cli_requested_route_no_returned_model_id'
                        row['cli_version']=request.get('cli_version')
                row['identity_evidence']=evidence
                row['provider_identity_eligible']=row['content_compatible'] and bool(candidate['prompt']) and row['model_provenance']=='provider_reported_exact_requested_id' and bool(job)
                row['controlled_route_eligible']=row['content_compatible'] and bool(candidate['prompt']) and row['model_provenance']=='controlled_cli_requested_route_no_returned_model_id' and bool(job)
                if not (row['provider_identity_eligible'] or row['controlled_route_eligible']):row['blockers'].append('no_durable_named_model_run_evidence')
                row['provenance_eligible']=row['content_compatible'] and not row['blockers']
                row['status']='reuse_candidate_pending_content_and_copying_review' if row['provenance_eligible'] else 'content_compatible_but_provenance_or_prompt_gap' if row['content_compatible'] else 'needs_new_generation'
            audit_rows.append(row)
    if errors:raise ValueError(errors)
    by_family=[]
    for family in FAMILIES:
        rs=[r for r in audit_rows if r['family']==family]
        by_family.append({'family':family,'model':MODELS[family],'target':len(rs),'exact_parent_slots':sum(r['exact_legacy_human_match'] for r in rs),
                          'content_compatible':sum(r['content_compatible'] for r in rs),'exact_prompt_and_provider_model':sum(r['provider_identity_eligible'] for r in rs),
                          'exact_prompt_and_controlled_requested_route':sum(r['controlled_route_eligible'] for r in rs),
                          'named_model_run_and_prompt_reuse_candidates':sum(r['provenance_eligible'] for r in rs),
                          'unfilled_at_provenance_gate':sum(not r['provenance_eligible'] for r in rs),
                          'provenance_counts':dict(Counter(r['model_provenance'] for r in rs if r['content_compatible'])),
                          'outcomes_for_exact_parents':dict(Counter(r['legacy_outcome'] for r in rs if r['exact_legacy_human_match']))})
    by_genre=[]
    for genre in sorted({r['genre'] for r in audit_rows}):
        rs=[r for r in audit_rows if r['genre']==genre]
        by_genre.append({'genre':genre,'humans':len(rs)//6,'target':len(rs),'content_compatible':sum(r['content_compatible'] for r in rs),
                         'provenance_eligible':sum(r['provenance_eligible'] for r in rs),
                         'remaining_at_provenance_gate':sum(not r['provenance_eligible'] for r in rs)})
    result={'schema_version':1,'audit_id':'generated-plan-fixed-human-1000-v1','human_freeze_sha256':sha((human_root/'freeze.json').read_bytes()),
            'human_index_sha256':sha((human_root/'human-index.jsonl').read_bytes()),'legacy_generation_index_sha256':sha((REPO_ROOT/'data/usage/length-v1-generations.jsonl').read_bytes()),
            'generation_started':False,'training_started':False,'target_outputs':len(audit_rows),'legacy_inventory_outcomes':dict(Counter(r['outcome'] for r in old_generations)),
            'legacy_matching_raw_artifacts_verified':artifacts,'by_family':by_family,'by_genre':by_genre,
            'meaning':'Reuse candidates pass parent/brief/artifact/prompt/model-identifier checks; content/copying/release review is separate and not claimed complete.'}
    write_jl(out/'reuse-matrix.jsonl',audit_rows);save_json(out/'audit.json',result)
    return current_plan(out,audit_rows)


def current_plan(out, historical_rows):
    """Reconcile agreed full collections and retained cohorts by exact model ID."""
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text())
    parent_rows={r['human_id']:r for r in historical_rows}
    humans={r['excerpt_id']:r for r in jl(REPO_ROOT/'data/collections/fixed-human-1000-v1/human-index.jsonl')}
    reusable={(r['human_id'],r['requested_model']):r for r in historical_rows if r['provenance_eligible']}
    rows=[];retained=[]
    for ident,parent in parent_rows.items():
        human=humans[ident]
        for model_key,model_id in config['models'].items():
            prior=reusable.get((ident,model_id))
            template=config['prompt_templates']['poetry' if parent['genre']=='poetry' else 'correspondence' if parent['genre']=='correspondence' else 'long_prose']
            row={k:parent[k] for k in ('human_id','human_text_sha256','genre','human_source','period','split','leakage_group')}
            row.update(target_slot_id=ident+':'+model_key,model_key=model_key,requested_model=model_id,
                       coverage='current_full' if model_key in config['current_model_keys'] else 'historical_full',
                       prompt_template_id=template,target_words=human['selected_words'] if human['natural_length_unit'] else config['long_prose_target_words'],
                       provenance_eligible=bool(prior),status='reuse_candidate_pending_content_and_copying_review' if prior else 'pending_generation',
                       legacy_generation_id=prior['legacy_generation_id'] if prior else None)
            if prior:
                for k in ('raw_artifact','raw_artifact_sha256','generated_text_sha256','brief_sha256','brief_source_text_sha256',
                          'prompt_sha256','model_provenance','reported_model_ids','identity_evidence','transport','cli_version','process_receipt_present'):
                    if k in prior:row[k]=prior[k]
            rows.append(row)
    full_ids=set(config['models'].values())
    for prior in historical_rows:
        if prior['provenance_eligible'] and prior['requested_model'] in config['retained_models']:
            if prior['requested_model'] in full_ids:raise ValueError('Model cannot be both full and retained-only')
            retained.append({**prior,'coverage':'retained_partial','new_generation_planned':False})
    reuse=sum(r['provenance_eligible'] for r in rows)
    if len(rows)!=config['full_collection_outcomes'] or reuse!=config['full_collection_reuse_candidates'] or len(retained)!=config['retained_outcomes']:
        raise ValueError('Agreed full/retained collection counts differ from config')
    if dict(Counter(r['requested_model'] for r in retained))!=config['retained_models']:
        raise ValueError('Retained model allocation differs from config')
    if len(rows)-reuse!=config['new_requests'] or reuse+len(retained)!=config['reuse_candidates']:
        raise ValueError('Agreed request/reuse counts differ from config')
    result={'collection_id':config['collection_id'],'status':config['status'],'record':config['record'],
            'human_freeze_sha256':config['human_freeze_sha256'],'full_model_count':len(config['models']),
            'full_collection_outcomes':len(rows),'full_collection_reuse_candidates':reuse,'retained_outcomes':len(retained),
            'total_outcomes':len(rows)+len(retained),'reuse_candidates':reuse+len(retained),'new_requests':len(rows)-reuse,
            'generation_started':False,'new_requests_completed':0,'generated_collection_frozen':False,
            'by_model':[{'model_key':key,'model':model,'outcomes':sum(r['model_key']==key for r in rows),
                         'reuse_candidates':sum(r['model_key']==key and r['provenance_eligible'] for r in rows)} for key,model in config['models'].items()],
            'retained_models':dict(Counter(r['requested_model'] for r in retained)),
            'full_collection_split_outcomes':dict(Counter(r['split'] for r in rows))}
    write_jl(out/'matched-model-matrix.jsonl',rows);write_jl(out/'retained-models.jsonl',retained)
    save_json(out/'collection-status.json',result)
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,default=REPO_ROOT/'data/generation-plan/fixed-human-1000-v1')
    args=ap.parse_args();print(json.dumps(audit(args.out),indent=2))

if __name__=='__main__':main()
