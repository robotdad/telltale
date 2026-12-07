"""Auditable provider Batch submission and collection for approved brief documents."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
import uuid
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA
from prose_detector.common.storage import check as storage_check
from prose_detector.generation.brief_documents import load_bank
from prose_detector.generation.check_api_access import NoRedirect, read_provider_keys, safe_error

ROOT=LOCAL_DATA/'generation/representative-v2'
PUBLIC=REPO_ROOT/'data/generation-plan/representative-v2/runs'


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_bytes((json.dumps(value,indent=2,ensure_ascii=False)+'\n').encode('utf-8'))
    temp.replace(path)


def save_matrix(path, rows):
    """Replace metadata atomically; a transient Windows lock must not truncate it."""
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temp.write_bytes(''.join(json.dumps(r)+'\n' for r in rows).encode('utf-8'))
    for attempt in range(5):
        try:
            temp.replace(path)
            return
        except OSError:
            if attempt==4:raise
            time.sleep(.5*(attempt+1))


def http(provider,method,path,key,body=None,content_type='application/json',timeout=90):
    origin='https://api.openai.com' if provider=='openai' else 'https://api.anthropic.com'
    if not path.startswith('/v1/'):
        raise ValueError('Unexpected API path')
    headers={'Content-Type':content_type}
    if provider=='openai':headers['Authorization']='Bearer '+key
    else:headers.update({'x-api-key':key,'anthropic-version':'2026-10-21'})
    data=json.dumps(body).encode('utf-8') if isinstance(body,dict) else body
    try:
        with build_opener(NoRedirect()).open(Request(origin+path,data=data,headers=headers,method=method),timeout=timeout) as response:
            return response.read()
    except HTTPError as error:
        raw=error.read();details=safe_error(raw)
        try:message=str(json.loads(raw).get('error',{}).get('message',''))
        except (ValueError,AttributeError):message=''
        message=message.replace(key,'[redacted]')
        for fragment in (key[:8],key[-8:],key[-4:]):
            if fragment:message=message.replace(fragment,'[redacted]')
        message=re.sub(r'sk-[^\s\"\'<>]+','[redacted]',message)
        raise RuntimeError(json.dumps({'http_status':error.code,'error':details,'message':message[:500]})) from None
    except (URLError,TimeoutError,OSError) as error:
        raise RuntimeError('network_error:'+type(error).__name__) from None


def request_body(model,prompt,limit):
    if model.startswith('claude-'):
        return {'model':model,'max_tokens':limit,'messages':[{'role':'user','content':prompt}]}
    return {'model':model,'input':prompt,'max_output_tokens':limit,'store':False}


def prepare(shard,ids=None):
    if not shard or not all(c.isalnum() or c in '-_' for c in shard):
        raise ValueError('Invalid shard name')
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text(encoding='utf-8'))
    if not config.get('generation_execution_authorized'):
        raise ValueError('Generation execution is not authorized in current record')
    bank=load_bank()
    freeze_path=REPO_ROOT/config.get('brief_bank_freeze','missing-freeze')
    if not freeze_path.is_file():raise ValueError('Approved bank freeze is required')
    freeze=json.loads(freeze_path.read_text(encoding='utf-8'))
    for document in freeze['documents']:
        if sha((REPO_ROOT/document['path']).read_bytes())!=document['sha256']:
            raise ValueError('Frozen brief document changed: '+document['path'])
    if ids:
        wanted=set(ids);bank=[r for r in bank if r['assignment_id'] in wanted]
        if len(bank)!=len(wanted):raise ValueError('Requested approved briefs missing')
    limits={r['requested_model']:r['standard_max_output_tokens'] for r in json.loads((REPO_ROOT/'data/generation-plan/representative-v2/model-output-limits.json').read_text())['models']}
    jobs=[]
    for key,model in config['models'].items():
        folder=ROOT/shard/key;path=folder/'job.json'
        if path.exists():
            job=json.loads(path.read_text(encoding='utf-8'))
            current={r['assignment_id']:r['prompt_sha256'] for r in bank}
            if job['prompt_hashes']!=current:raise ValueError('Existing shard is bound to different prompts')
            jobs.append(path);continue
        wanted={r['assignment_id'] for r in bank}
        for prior_path in ROOT.glob('*/'+key+'/job.json'):
            prior=json.loads(prior_path.read_text(encoding='utf-8'))
            if wanted.intersection(prior['prompt_hashes']):
                raise ValueError('Assignment already reserved in another shard: '+prior['shard'])
        provider='anthropic' if model.startswith('claude-') else 'openai'
        requests=[];records=[]
        for brief in bank:
            cid=key+'-'+sha(brief['assignment_id'].encode())[:24]
            body=request_body(model,brief['prompt'],limits[model])
            requests.append({'custom_id':cid,'params':body} if provider=='anthropic' else {'custom_id':cid,'method':'POST','url':'/v1/responses','body':body})
            records.append({'custom_id':cid,'assignment_id':brief['assignment_id'],'prompt_sha256':brief['prompt_sha256'],'source_document':brief['source_document'],'split':brief['split'],'genre':brief['genre'],'requested_model':model,'exact_request_body':body})
        folder.mkdir(parents=True,exist_ok=True)
        payload={'requests':requests} if provider=='anthropic' else requests
        save(folder/'payload.json',payload)
        (folder/'requests.jsonl').write_bytes(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records).encode('utf-8'))
        save(path,{'shard':shard,'model_key':key,'model':model,'provider':provider,'state':'prepared','count':len(records),'created_at':now(),'runner_sha256':sha(Path(__file__).read_bytes()),'prompt_hashes':{r['assignment_id']:r['prompt_sha256'] for r in bank},'max_output_tokens':limits[model],'other_sampling_and_reasoning_settings':'omitted_provider_defaults','payload_sha256':sha((folder/'payload.json').read_bytes())})
        jobs.append(path)
    return jobs


def submit_one(path,keys):
    job=json.loads(path.read_text(encoding='utf-8'));provider=job['provider'];folder=path.parent
    if job.get('batch_id') or job['state'] not in {'prepared','submission_rejected'}:
        return public_job(job)
    if not keys.get(provider):raise ValueError('Missing provider credential')
    if sha((folder/'payload.json').read_bytes())!=job['payload_sha256']:
        raise ValueError('Prepared request payload changed; refusing submission')
    job.update(state='submission_started',submission_started_at=now());save(path,job)
    try:
        payload=json.loads((folder/'payload.json').read_text(encoding='utf-8'))
        if provider=='openai':
            if not job.get('input_file_id'):
                raw=''.join(json.dumps(r)+'\n' for r in payload).encode('utf-8')
                boundary='prosedetector'+uuid.uuid4().hex
                multipart=(f'--{boundary}\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="batch.jsonl"\r\nContent-Type: application/jsonl\r\n\r\n').encode()+raw+f'\r\n--{boundary}--\r\n'.encode()
                uploaded=json.loads(http(provider,'POST','/v1/files',keys[provider],multipart,'multipart/form-data; boundary='+boundary))
                job['input_file_id']=uploaded['id'];save(path,job)
            body={'input_file_id':job['input_file_id'],'endpoint':'/v1/responses','completion_window':'24h','metadata':{'project':'prose-detector','collection':job.get('collection','representative-v2'),'shard':job['shard'],'model_key':job['model_key']}}
            response=json.loads(http(provider,'POST','/v1/batches',keys[provider],body))
        else:response=json.loads(http(provider,'POST','/v1/messages/batches',keys[provider],payload))
        save(folder/'submission-response.json',response)
        job.update(batch_id=response['id'],state='submitted',submitted_at=now(),provider_status=response.get('status',response.get('processing_status')))
        job.pop('error',None)
    except (RuntimeError,ValueError,KeyError) as error:
        # Never blindly resubmit an ambiguous timeout: the provider may have accepted it.
        details=str(error)
        uncertain='network_error' in details or '"http_status": 5' in details
        job.update(state='submission_uncertain' if uncertain else 'submission_rejected',error=details)
    save(path,job);return public_job(job)


def public_job(job):
    return {k:job[k] for k in ('shard','model_key','model','provider','state','route','count','batch_id','provider_status','submitted_at','collected_at','outcomes','error') if k in job}


def extract_result(provider,item):
    if provider=='openai':
        body=(item.get('response') or {}).get('body') or {}
        error=item.get('error') or body.get('error')
        content=[c for x in body.get('output',[]) if x.get('type')=='message' for c in x.get('content',[])]
        text='\n'.join(c.get('text','') for c in content if c.get('type')=='output_text')
        refusal=any(c.get('type')=='refusal' for c in content)
        stop=(body.get('incomplete_details') or {}).get('reason') or body.get('status')
    else:
        result=item.get('result',{});body=result.get('message') or {};error=result.get('error') or (result.get('type') if result.get('type')!='succeeded' else None)
        text='\n'.join(c.get('text','') for c in body.get('content',[]) if c.get('type')=='text')
        refusal=body.get('stop_reason')=='refusal';stop=body.get('stop_reason')
    outcome='failed' if error else 'refusal' if refusal else 'truncated' if stop in {'max_tokens','max_output_tokens','model_context_window_exceeded'} else 'response_with_text' if text else 'empty_response'
    return {'text':text,'text_sha256':sha(text.encode('utf-8')),'outcome':outcome,'stop_reason':stop,'reported_model':body.get('model'),'usage':body.get('usage')}


def poll_one(path,keys):
    job=json.loads(path.read_text(encoding='utf-8'));folder=path.parent;provider=job['provider']
    if job['state']=='collected' and (folder/'outputs.jsonl').is_file():return public_job(job)
    if not job.get('batch_id'):return public_job(job)
    api_path=('/v1/batches/' if provider=='openai' else '/v1/messages/batches/')+job['batch_id']
    try:
        response=json.loads(http(provider,'GET',api_path,keys[provider]));save(folder/'latest-status.json',response)
        job['provider_status']=response.get('status',response.get('processing_status'));job['last_checked_at']=now()
        ended=job['provider_status']=='completed' if provider=='openai' else job['provider_status']=='ended'
        if ended:
            if provider=='openai':
                raw=b''
                for field in ('output_file_id','error_file_id'):
                    if response.get(field):raw+=http(provider,'GET','/v1/files/'+response[field]+'/content',keys[provider])+b'\n'
            else:raw=http(provider,'GET',api_path+'/results',keys[provider])
            (folder/'results.raw.jsonl').write_bytes(raw)
            requests={r['custom_id']:r for r in map(json.loads,(folder/'requests.jsonl').read_text(encoding='utf-8').splitlines())}
            normalized=[];seen=set()
            for item in (json.loads(s) for s in raw.decode('utf-8').splitlines() if s.strip()):
                cid=item['custom_id']
                if cid in seen or cid not in requests:raise ValueError('Unknown or repeated result ID')
                seen.add(cid);record=requests[cid]
                normalized.append({k:record[k] for k in ('custom_id','assignment_id','prompt_sha256','split','genre','requested_model')}|extract_result(provider,item))
            if seen!=set(requests):raise ValueError('Batch result count differs from submitted request count')
            (folder/'outputs.jsonl').write_bytes(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in normalized).encode('utf-8'))
            from collections import Counter
            job.update(state='collected',collected_at=now(),outcomes=dict(Counter(r['outcome'] for r in normalized)))
        elif job['provider_status'] in {'failed','expired','cancelled'}:
            job['state']='batch_'+job['provider_status']
        else:job['state']='processing'
        job.pop('error',None)
    except (RuntimeError,ValueError,KeyError) as error:job['error']=str(error)
    save(path,job);return public_job(job)


def run(action,shard,ids=None,models=None):
    storage_check(additional=256*1024*1024)
    jobs=prepare(shard,ids) if action=='submit' else sorted((ROOT/shard).glob('*/job.json'))
    if models:jobs=[p for p in jobs if p.parent.name in models]
    keys=read_provider_keys(Path.home()/'.env',include_user_environment=True)
    function=submit_one if action=='submit' else poll_one
    with ThreadPoolExecutor(max_workers=10) as pool:results=list(pool.map(lambda p:function(p,keys),jobs))
    # A model-filtered continuation must not erase the other models from public status.
    results=[public_job(json.loads(p.read_text(encoding='utf-8'))) for p in sorted((ROOT/shard).glob('*/job.json'))]
    report={'collection':'generated-representative-v2','shard':shard,'checked_at':now(),'jobs':results,'submitted_requests':sum(r['count'] if r.get('batch_id') else sum(r.get('outcomes',{}).values()) for r in results)}
    save(PUBLIC/(shard+'.json'),report)
    refresh_status()
    return report


def refresh_status():
    """Update metadata and the single generation record from actual saved job receipts."""
    from collections import Counter
    from datetime import timedelta
    jobs=[json.loads(p.read_text(encoding='utf-8')) for p in sorted(ROOT.glob('*/*/job.json'))]
    submitted=sum(j['count'] if j.get('batch_id') else sum(j.get('outcomes',{}).values()) for j in jobs)
    outcomes=Counter()
    for j in jobs:outcomes.update(j.get('outcomes',{}))
    returned=sum(outcomes.values())
    path=REPO_ROOT/'data/generation-plan/representative-v2/collection-status.json'
    status=json.loads(path.read_text(encoding='utf-8'))
    freeze_path=REPO_ROOT/'data/collections/generated-representative-v2/freeze.json'
    frozen=freeze_path.is_file()
    admitted_works=0
    if frozen:
        with (freeze_path.parent/'generated-index.jsonl').open(encoding='utf-8') as stream:
            admitted_works=len({(r['model_key'],r['assignment_id']) for r in map(json.loads,stream)})
    status.update(status='frozen' if frozen else 'baseline_complete' if returned==8000 else 'generation_in_progress',assignments_authored=800,assignments_approved=800,generation_started=True,requests_submitted=submitted,responses_collected=returned,outcomes=dict(outcomes),accepted_works=admitted_works,generated_collection_frozen=frozen,last_updated_at=now(),batches=[public_job(j) for j in jobs])
    save(path,status)
    # Keep the public 8,000-slot matrix consistent with actual per-work receipts.
    bindings={};outputs={}
    for job in jobs:
        folder=ROOT/job['shard']/job['model_key']
        for ident in job['prompt_hashes']:
            pair=(ident,job['model_key'])
            if pair in bindings:raise ValueError('Work reserved in multiple shards')
            bindings[pair]=job
        if (folder/'outputs.jsonl').is_file():
            for line in (folder/'outputs.jsonl').read_text(encoding='utf-8').splitlines():
                value=json.loads(line)
                outputs[(value['assignment_id'],job['model_key'])]={k:value.get(k) for k in ('custom_id','text_sha256','outcome','stop_reason','reported_model')}
    matrix=REPO_ROOT/'data/generation-plan/representative-v2/slot-matrix.jsonl'
    rows=[json.loads(line) for line in matrix.read_text(encoding='utf-8').splitlines()]
    for row in rows:
        pair=(row['assignment_id'],row['model_key']);job=bindings.get(pair)
        row['status']='approved_pending_submission';row['used_for_training']=False
        if job:
            row.update(shard=job['shard'],prompt_sha256=job['prompt_hashes'][row['assignment_id']],batch_id=job.get('batch_id'),status='batch_'+job['state'] if job.get('batch_id') else 'prepared_pending_pilot')
            row['request_snapshot']='private://generation/representative-v2/'+job['shard']+'/'+job['model_key']+'/requests.jsonl'
        if pair in outputs:
            output=outputs[pair]
            row.update(generation_id='representative-v2:'+row['model_key']+':'+sha(row['assignment_id'].encode())[:24],status='response_collected_pending_content_review',**output)
            row['raw_results_artifact']='private://generation/representative-v2/'+job['shard']+'/'+job['model_key']+'/results.raw.jsonl'
            if job.get('route') in ('regular','batch_recovery_and_regular'):
                individual=ROOT/job['shard']/job['model_key']/'regular'/output['custom_id']/'response.json'
                if individual.is_file():
                    row.update(route='regular',batch_id=None,raw_results_artifact='private://'+individual.relative_to(LOCAL_DATA).as_posix())
                else:
                    row['route']='recovered_batch'
    save_matrix(matrix,rows)
    record=REPO_ROOT/'docs/GENERATION-RECORD.md'
    content=record.read_text(encoding='utf-8')
    start='<!-- BEGIN GENERATED EXECUTION STATUS -->';end='<!-- END GENERATED EXECUTION STATUS -->'
    if start in content and end in content:
        stamp=datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=-8))).strftime('%d %B %Y %H:%M PST')
        lines=[start,'','Snapshot: '+stamp+'. Counts use batch receipts and completed regular-API shards.','',f'**800 briefs approved. {submitted:,} / 8,000 baseline requests accounted for, with {returned:,} responses collected.**','',f"Collected outcomes: {dict(outcomes)}.",'','| Model | Pilot | Remaining 788 | Collected responses |','| --- | --- | --- | ---: |']
        for key in ('sol','terra','luna','opus','sonnet','haiku','gpt4o','opus45','sonnet46','sol56'):
            selected=[j for j in jobs if j['model_key']==key];by={j['shard']:j for j in selected}
            def state(shard):
                j=by.get(shard,{})
                return j.get('state','not prepared')+(' ('+j.get('provider_status','')+')' if j.get('provider_status') else '')
            lines.append('| '+key+' | '+state('pilot-12')+' | '+state('remainder-788')+' | '+str(sum(sum(j.get('outcomes',{}).values()) for j in selected))+' |')
        lines+=['','Batch IDs and per-model receipts: [pilot](../data/generation-plan/representative-v2/runs/pilot-12.json), [remainder](../data/generation-plan/representative-v2/runs/remainder-788.json).','',end]
        before=content.split(start)[0];after=content.split(end,1)[1]
        record.write_text(before+'\n'.join(lines)+after,encoding='utf-8')
    return status


def supervise(max_seconds=86400):
    """Collect results and release a prepared remainder only after that model's pilot passes."""
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text(encoding='utf-8'))
    pilot_ids=set(config['preview_assignment_order'])
    remainder=[r['assignment_id'] for r in load_bank() if r['assignment_id'] not in pilot_ids]
    deadline=time.monotonic()+max_seconds
    while time.monotonic()<deadline:
        run('poll','pilot-12')
        ready=[]
        for path in (ROOT/'pilot-12').glob('*/job.json'):
            pilot=json.loads(path.read_text(encoding='utf-8'))
            target=ROOT/'remainder-788'/path.parent.name/'job.json'
            job=json.loads(target.read_text(encoding='utf-8'))
            if pilot['state']=='collected' and pilot.get('outcomes')=={'response_with_text':12} and job['state']=='prepared':ready.append(pilot['model_key'])
        if ready:run('submit','remainder-788',remainder,ready)
        run('poll','remainder-788')
        jobs=[json.loads(p.read_text(encoding='utf-8')) for p in ROOT.glob('*/*/job.json')]
        save(ROOT/'supervisor-state.json',{'checked_at':now(),'state':'running','collected_responses':sum(sum(j.get('outcomes',{}).values()) for j in jobs),'max_seconds':max_seconds})
        if len(jobs)==20 and all(j['state']=='collected' for j in jobs):
            save(ROOT/'supervisor-state.json',{'checked_at':now(),'state':'complete','collected_responses':8000});return
        if any(j['state']=='submission_uncertain' for j in jobs):
            save(ROOT/'supervisor-state.json',{'checked_at':now(),'state':'needs_attention','reason':'Ambiguous submission is never automatically repeated'});return
        time.sleep(30)
    save(ROOT/'supervisor-state.json',{'checked_at':now(),'state':'time_limit_reached','remaining_action':'Inspect saved batch receipts; no automatic re-submissions'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['submit','poll','supervise'])
    parser.add_argument('--shard',required=True)
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--models',nargs='+')
    args=parser.parse_args()
    if args.action=='supervise':
        supervise();return
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text(encoding='utf-8'))
    ids=config['preview_assignment_order'] if args.pilot else None
    if not args.pilot and args.action=='submit':
        # Never double-submit pilot assignments in a full remainder shard.
        pilot=set(config['preview_assignment_order'])
        ids=[r['assignment_id'] for r in load_bank() if r['assignment_id'] not in pilot]
    print(json.dumps(run(args.action,args.shard,ids,args.models),indent=2))


if __name__=='__main__':main()
