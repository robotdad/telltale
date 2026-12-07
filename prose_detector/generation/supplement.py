"""Authorized shared complete-work supplement, staged by measured passage yield."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time

from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA
from prose_detector.generation import api_batches as api
from prose_detector.generation.brief_documents import parse_document, digest, load_bank as base_bank
from prose_detector.generation.check_api_access import read_provider_keys
from prose_detector.review import returned_works as rw
from prose_detector.review import generated_collection as gc
from prose_detector.review.extraction_capacity import windows, QUOTAS, GENRES

BANK=REPO_ROOT/'datasets/generated/briefs/representative-v2-supplement-01'
PUBLIC=REPO_ROOT/'data/generation-plan/representative-v2/supplement-01'
ROOT=LOCAL_DATA/'generation/representative-v2-supplement-01'
CONFIG=REPO_ROOT/'configs/generation_supplement_01.json'
PILOT={'fiction':10,'essays_reviews_memoir_personal_narrative':10,'journalism_reportage':20,'expository':10}


def role(model_key):
    path=REPO_ROOT/'configs/generator_roles.json'
    if not path.exists():return 'primary_candidate'
    roles=rw.read_json(path)
    return roles['models'].get(model_key,{}).get('role',roles['default_role'])


def config():
    c=rw.read_json(CONFIG)
    authority=PUBLIC/'execution-authorization.json'
    if authority.exists() and rw.read_json(authority)['configuration_sha256']!=api.sha(CONFIG.read_bytes()):
        raise ValueError('Authorized supplement configuration changed')
    if not c.get('execution_authorized') or c['total_request_cap']!=3840:
        raise ValueError('Supplement execution authorization/cap missing')
    if sum(sum(m['caps'].values()) for m in c['models'].values())!=c['total_request_cap']:
        raise ValueError('Supplement cap arithmetic differs')
    base=rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json')['models']
    if any(m['model']!=base[k] for k,m in c['models'].items()):
        raise ValueError('Supplement model identity changed')
    return c


def load_bank():
    rows=[]
    for path in sorted(BANK.rglob('batch-*.md')):
        rows.extend(parse_document(path.read_text(encoding='utf-8'),path.relative_to(REPO_ROOT).as_posix()))
    seen=set(); hashes=set()
    for r in rows:
        if r['assignment_id'] in seen or r['prompt_sha256'] in hashes:
            raise ValueError('Duplicate supplement assignment or prompt')
        if r['genre'] not in PILOT or r['condition']!='supplement-01' or r['status']!='approved':
            raise ValueError('Unexpected supplement condition/approval')
        seen.add(r['assignment_id']);hashes.add(r['prompt_sha256'])
    return sorted(rows,key=lambda r:r['assignment_id'])


def freeze():
    rows=load_bank()
    initial=[r for r in rows if r['stage']=='pilot']
    if Counter(r['genre'] for r in initial)!=Counter(PILOT):
        raise ValueError('Exactly fifty shared pilot briefs required')
    previous=PUBLIC/'current-freeze.json'
    if previous.exists():
        old=rw.read_json(previous)
        for d in old['documents']:
            if api.sha((REPO_ROOT/d['path']).read_bytes())!=d['sha256']:
                raise ValueError('A frozen supplement source document changed')
    documents=[{'path':p.relative_to(REPO_ROOT).as_posix(),'sha256':api.sha(p.read_bytes())} for p in sorted(BANK.rglob('batch-*.md'))]
    bank_sha=digest('\n'.join(r['assignment_id']+' '+r['prompt_sha256'] for r in rows))
    value={'condition':'supplement-01','frozen_at':api.now(),'briefs':len(rows),'pilot_briefs':50,
           'prompt_bank_sha256':bank_sha,'documents':documents,
           'prompts':{r['assignment_id']:r['prompt_sha256'] for r in rows},
           'exact_duplicates':0,'local_or_helper_model_calls':0,
           'authoring':'Codex directly authored; deterministic file rendering only'}
    immutable=PUBLIC/'freezes'/f"{len(rows):04}-{bank_sha[:16]}.json"
    if not immutable.exists():gc.save(immutable,value)
    gc.save(previous,value)
    gc.save_lines(PUBLIC/'brief-index.jsonl',({k:r[k] for k in ('assignment_id','genre','subform','split','stage','prompt_sha256','source_document','topic_group')} for r in rows))
    return {'briefs':len(rows),'pilot_briefs':50,'bank_sha256':bank_sha}


def verified_bank():
    f=rw.read_json(PUBLIC/'current-freeze.json')
    rows=[]
    for d in f['documents']:
        path=REPO_ROOT/d['path']
        if api.sha(path.read_bytes())!=d['sha256']:
            raise ValueError('Frozen supplement source changed')
        rows.extend(parse_document(path.read_text(encoding='utf-8'),d['path']))
    if {r['assignment_id']:r['prompt_sha256'] for r in rows}!=f['prompts']:
        raise ValueError('Authored briefs need an explicit freeze extension')
    return rows


def tranche_size(deficit,remaining_cap,roots,returned):
    rate=roots/returned if returned else 1.0
    return min(50,remaining_cap,math.ceil(deficit/max(rate,.01)))


def jobs(root=None):
    return [rw.read_json(p) for p in sorted((root or ROOT).glob('*/*/job.json'))]


def prepare_job(shard,model_key,briefs,c,root=None):
    root=root or ROOT
    folder=root/shard/model_key;path=folder/'job.json'
    prompts={r['assignment_id']:r['prompt_sha256'] for r in briefs}
    if path.exists():
        if rw.read_json(path)['prompt_hashes']!=prompts:raise ValueError('Existing job bound to other inputs')
        return path
    if role(model_key)=='historical_diagnostic_only':
        raise ValueError('Model is diagnostic-only; no new generation authorized')
    prior=[j for j in jobs(root) if j['model_key']==model_key]
    reserved={a for j in prior for a in j['prompt_hashes']}
    if reserved.intersection(prompts):raise ValueError('Work already reserved; no rerolls')
    limits={r['requested_model']:r['standard_max_output_tokens'] for r in rw.read_json(REPO_ROOT/'data/generation-plan/representative-v2/model-output-limits.json')['models']}
    model=c['models'][model_key]['model'];provider='anthropic' if model.startswith('claude-') else 'openai'
    records=[];payload=[]
    for brief in briefs:
        genre=brief['genre'];cap=c['models'][model_key]['caps'][genre]
        consumed=sum(sum(1 for a in j['assignment_genres'].values() if a==genre) for j in prior)
        if consumed+sum(r['genre']==genre for r in briefs)>cap:
            raise ValueError('Per-model/genre cap exceeded')
        cid=model_key+'-'+digest(brief['assignment_id'])[:24]
        body=api.request_body(model,brief['prompt'],limits[model])
        records.append({'custom_id':cid,'assignment_id':brief['assignment_id'],'prompt_sha256':brief['prompt_sha256'],
                        'source_document':brief['source_document'],'split':brief['split'],'genre':genre,
                        'requested_model':model,'exact_request_body':body})
        payload.append({'custom_id':cid,'params':body} if provider=='anthropic' else {'custom_id':cid,'method':'POST','url':'/v1/responses','body':body})
    gc.save(folder/'payload.json',{'requests':payload} if provider=='anthropic' else payload)
    gc.save_lines(folder/'requests.jsonl',records)
    gc.save(path,{'shard':shard,'model_key':model_key,'model':model,'provider':provider,'condition':'supplement-01',
                  'state':'prepared','count':len(records),'created_at':api.now(),'prompt_hashes':prompts,
                  'assignment_genres':{r['assignment_id']:r['genre'] for r in briefs},
                  'max_output_tokens':limits[model],'other_sampling_and_reasoning_settings':'omitted_provider_defaults',
                  'payload_sha256':api.sha((folder/'payload.json').read_bytes()),
                  'runner_sha256':api.sha(Path(__file__).read_bytes())})
    source=Path(__file__).read_bytes();snapshot=root/'source-snapshots'/(api.sha(source)+'.py')
    if not snapshot.exists():snapshot.parent.mkdir(parents=True,exist_ok=True);snapshot.write_bytes(source)
    return path


def submit_pilot():
    c=config();bank=verified_bank();keys=read_provider_keys(REPO_ROOT/'.env',include_user_environment=True)
    receipts=[]
    for key,m in c['models'].items():
        if role(key)=='historical_diagnostic_only':
            existing=ROOT/'pilot'/key/'job.json'
            if existing.exists():receipts.append(api.public_job(rw.read_json(existing)))
            continue
        briefs=[r for r in bank if r['stage']=='pilot' and m['caps'][r['genre']]>0]
        path=prepare_job('pilot',key,briefs,c)
        receipts.append(api.submit_one(path,keys))
    gc.save(PUBLIC/'pilot-submission.json',{'checked_at':api.now(),'jobs':receipts,'requests_accepted':sum(j['count'] for j in receipts if j.get('batch_id'))})
    return receipts


def measure(rows,works):
    cache=ROOT/'capacity-cache.json'
    prior=rw.read_json(cache) if cache.exists() else {}
    for r in rows:
        ident=r['review_id']
        if ident in prior and prior[ident]['text_sha256']==r['text_sha256']:continue
        spans=windows(works[ident][1],1000)
        count=0 if r['outcome'] in ('failed','empty_response','refusal') else len(spans)
        prior[ident]={'assignment_id':r['assignment_id'],'model_key':r['model_key'],'genre':r['genre'],
                      'text_sha256':r['text_sha256'],'outcome':r['outcome'],'long_roots':count,
                      'capacity_windows':spans,'all_original_outcomes_retained':True}
    gc.save(cache,prior)
    return prior


def pilot_decision(pilot_count,pilot_returned,long_roots):
    if pilot_returned<pilot_count:return 'pilot_pending'
    return 'pass' if long_roots>=pilot_count else 'hold_low_yield'


def tick(submit_bulk=True):
    c=config();bank=verified_bank();byid={r['assignment_id']:r for r in bank}
    keys=read_provider_keys(REPO_ROOT/'.env',include_user_environment=True)
    for path in sorted(ROOT.glob('*/*/job.json')):api.poll_one(path,keys)
    js=jobs()
    rows,works=rw.collect(source=ROOT,bank=byid,models={k:m['model'] for k,m in c['models'].items()})
    measured=measure(rows,works)
    # Jev alone performs bulk content review. Full requests/raw results remain private.
    pending_review=[]
    for r in rows:
        path=rw.PRIVATE/'items'/r['review_id']/'request.json'
        body=rw.payload(works[r['review_id']][0],works[r['review_id']][1])
        if path.exists() and rw.read_json(path)!=body:raise ValueError('Review input changed')
        if not path.exists():gc.save(path,body)
        if role(r['model_key'])!='historical_diagnostic_only' and not (path.parent/'result.json').exists() and not (path.parent/'started.json').exists():pending_review.append(r)
    if pending_review:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(lambda r:rw.review_one(r,rw.key()),pending_review))
    review_results=[]
    for r in rows:
        path=rw.PRIVATE/'items'/r['review_id']/'result.json'
        if path.exists():review_results.append(rw.read_json(path))
    cells=[]
    for key,m in c['models'].items():
        for genre,cap in m['caps'].items():
            if not cap:continue
            pcount=PILOT[genre]
            pr=[r for r in rows if r['model_key']==key and r['genre']==genre and byid[r['assignment_id']]['stage']=='pilot']
            proots=sum(measured[r['review_id']]['long_roots'] for r in pr)
            decision=pilot_decision(pcount,len(pr),proots)
            selected=[j for j in js if j['model_key']==key]
            used={a for j in selected for a in j['prompt_hashes']}
            consumed=sum(g==genre for j in selected for g in j['assignment_genres'].values())
            returned=[r for r in rows if r['model_key']==key and r['genre']==genre]
            roots=sum(measured[r['review_id']]['long_roots'] for r in returned)
            deficit=max(0,m['deficits'][genre]-roots)
            active=any(j['state'] not in ('collected','batch_failed','batch_expired','batch_cancelled') and genre in j['assignment_genres'].values() for j in selected)
            ambiguous=any(j['state'] in ('submission_uncertain','submission_started') for j in selected)
            cell={'model_key':key,'genre':genre,'model_role':role(key),'baseline_deficit':m['deficits'][genre],'cap':cap,'reserved_requests':consumed,
                  'returned':len(returned),'long_roots':roots,'remaining_long_roots':deficit,
                  'pilot_requests':pcount,'pilot_returned':len(pr),'pilot_long_roots':proots,
                  'pilot_mean_roots_per_request':round(proots/pcount,3) if len(pr)==pcount else None,'pilot_decision':decision}
            if role(key)=='historical_diagnostic_only':cell['next_action']='historical_diagnostic_only_no_new_calls'
            elif deficit==0:cell['next_action']='target_covered'
            elif ambiguous:cell['next_action']='submission_ambiguous_needs_inspection'
            elif decision!='pass':cell['next_action']=decision
            elif active:cell['next_action']='await_accepted_batch'
            elif consumed>=cap:cell['next_action']='cap_reached'
            else:
                eligible=[r for r in bank if r['genre']==genre and r['stage']!='pilot' and r['assignment_id'] not in used]
                want=tranche_size(deficit,cap-consumed,roots,len(returned))
                cell['next_action']='awaiting_authored_frozen_briefs' if len(eligible)<want else 'ready'
                cell['next_tranche_count']=want
                if submit_bulk and len(eligible)>=want:
                    shard=f'bulk-{genre}-{consumed:04}'
                    path=prepare_job(shard,key,eligible[:want],c)
                    result=api.submit_one(path,keys)
                    cell['next_action']='bulk_'+result['state'];cell['submitted_next_tranche']=want
                    js=jobs()
            cells.append(cell)
    summary={'checked_at':api.now(),'condition':'supplement-01','briefs_authored':len(bank),'pilot_briefs':50,
             'pilot_requests_accepted':sum(j['count'] for j in js if j['shard']=='pilot' and j.get('batch_id')),
             'requests_accepted':sum(j['count'] for j in js if j.get('batch_id')),'total_request_cap':c['total_request_cap'],
             'responses_collected':len(rows),'jev_reviewed':sum(r['status']=='reviewed' for r in review_results),
             'active_primary_request_cap':sum(sum(m['caps'].values()) for k,m in c['models'].items() if role(k)!='historical_diagnostic_only'),
             'historical_diagnostic_requests_accepted':sum(j['count'] for j in js if j.get('batch_id') and role(j['model_key'])=='historical_diagnostic_only'),
             'outcomes':dict(Counter(r['outcome'] for r in rows)),'cells':cells,
             'policy':'All outcomes retained; fidelity secondary; no continuations/rerolls; no human changes; no training'}
    gc.save(PUBLIC/'status.json',summary)
    gc.save_lines(PUBLIC/'review-results.jsonl',review_results)
    gc.save_lines(PUBLIC/'capacity-witnesses.jsonl',measured.values())
    render(summary)
    return summary


def render(s):
    lines=['# Supplement 01 execution record','',f"Updated: {s['checked_at']}. Authored briefs: {s['briefs_authored']}. Pilot accepted: {s['pilot_requests_accepted']}/380. Total accepted: {s['requests_accepted']}/{s['total_request_cap']}. Returned: {s['responses_collected']}. Jev reviewed: {s['jev_reviewed']}.",'',s['policy'],'',
           'GPT-4o is historical diagnostics only: excluded from primary training, no further generation. Already accepted work is collected and preserved; its unused budget is not reassigned. Active seven-model supplement cap: '+str(s['active_primary_request_cap'])+'.','',
           'Yield = disjoint sentence-aligned 900–1,100-word roots per requested work, maximum two. Threshold: mean at least 1.0 for that model/genre. API failures/refusals remain recorded and count zero toward useful yield. No fidelity filtering.','',
           '| Model | Genre | Pilot returned | Pilot roots | Mean | Decision | New roots total | Remaining roots | Calls reserved / cap | Next action |',
           '| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |']
    for r in s['cells']:
        lines.append(f"| {r['model_key']} | {r['genre']} | {r['pilot_returned']}/{r['pilot_requests']} | {r['pilot_long_roots']} | {r['pilot_mean_roots_per_request']} | {r['pilot_decision']} | {r['long_roots']} | {r['remaining_long_roots']} | {r['reserved_requests']}/{r['cap']} | {r['next_action']} |")
    lines+=['','The original 800/model baseline condition remains separate. Each model/genre stops at target or cap; held cells receive no automatic expansion or longer reroll. Pending Opus/Luna baseline data do not create new supplement allocations. Exact source prompts are linked from `brief-index.jsonl`; all raw requests/results are private.','']
    (PUBLIC/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')


def baseline_tick():
    api.run('poll','pilot-12')
    ready=[]
    for path in api.ROOT.glob('pilot-12/*/job.json'):
        pilot=rw.read_json(path);remainder=rw.read_json(api.ROOT/'remainder-788'/path.parent.name/'job.json')
        if pilot['state']=='collected' and pilot.get('outcomes')=={'response_with_text':12} and remainder['state']=='prepared':ready.append(path.parent.name)
    if ready:
        c=rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json');exclude=set(c['preview_assignment_order'])
        api.run('submit','remainder-788',[r['assignment_id'] for r in base_bank() if r['assignment_id'] not in exclude],ready)
    api.run('poll','remainder-788')
    return gc.run(workers=4)


def supervise(max_seconds=86400):
    with gc.supervisor_lock():
        deadline=time.monotonic()+max_seconds
        while time.monotonic()<deadline:
            try:
                baseline=baseline_tick();s=tick()
                waiting=any(r['next_action'] in ('pilot_pending','await_accepted_batch','awaiting_authored_frozen_briefs','ready') or r['next_action'].startswith('bulk_') for r in s['cells'])
                state='running' if waiting or baseline['status']!='complete' else 'complete_or_held'
                gc.save(ROOT/'supervisor-state.json',{'checked_at':api.now(),'state':state,'baseline':baseline,
                                                     'supplement_accepted':s['requests_accepted'],'supplement_returned':s['responses_collected']})
                if state=='complete_or_held':return
            except (OSError,RuntimeError,ValueError) as error:
                import traceback
                traceback.print_exc()
                gc.save(ROOT/'supervisor-state.json',{'checked_at':api.now(),'state':'retrying','error_type':type(error).__name__})
            time.sleep(30)
        gc.save(ROOT/'supervisor-state.json',{'checked_at':api.now(),'state':'time_limit_reached'})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['freeze','submit-pilot','tick','supervise']);a=p.parse_args()
    if a.action=='freeze':result=freeze()
    elif a.action=='submit-pilot':result=submit_pilot()
    elif a.action=='tick':result=tick()
    else:result=supervise()
    if result is not None:print(json.dumps(result),flush=True)


if __name__=='__main__':main()
