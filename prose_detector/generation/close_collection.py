"""December 6 authorized closeout. Reuses frozen complete-work requests."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import sys
import time

from prose_detector.generation import supplement as su, api_batches as api
from prose_detector.review import returned_works as rw, generated_collection as gc
from prose_detector.review.extraction_capacity import windows

ROOT = su.ROOT.parent / 'representative-v2-closeout'
PUBLIC = su.PUBLIC.parent / 'closeout'
CELLS = {'sol': ('essays_reviews_memoir_personal_narrative', 233),
         'opus': ('journalism_reportage', 165)}

def lines(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def regular_openai(path,keys,workers=12):
    job = rw.read_json(path)
    if job['provider'] != 'openai' or job.get('batch_id'):
        raise ValueError('Regular dispatch requires an unsubmitted OpenAI shard')
    folder = path.parent
    job.update(state='regular_started',route='regular')
    gc.save(path,job)
    requests = lines(folder/'requests.jsonl')
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i in range(0,len(requests),workers):
            results.extend(pool.map(direct_one,[(folder,r,keys['openai']) for r in requests[i:i+workers]]))
    raw = []
    for request in requests:
        cid = request['custom_id']
        raw.append({'custom_id':cid,'response':{'status_code':200,'body':rw.read_json(folder/'regular'/cid/'response.json')}})
    gc.save_lines(folder/'results.raw.jsonl',raw)
    gc.save_lines(folder/'outputs.jsonl',results)
    job.update(state='collected',collected_at=api.now(),outcomes=dict(Counter(r['outcome'] for r in results)))
    gc.save(path,job)

def fill(model, keys):
    genre, target = CELLS[model]
    prior = {assignment for job in su.jobs() if job['model_key']==model for assignment in job['prompt_hashes']}
    bank = sorted((b for b in su.verified_bank() if b['genre']==genre and b['assignment_id'] not in prior), key=lambda b:b['assignment_id'])
    config = {'models':{model:{'model':rw.read_json(api.REPO_ROOT/'configs/generation_fixed_humans.json')['models'][model],
                               'caps':{genre:len(bank)}}}}
    while True:
        reserved=set()
        roots=0
        jobs=[]
        for path in sorted(ROOT.glob('*/'+model+'/job.json')):
            job=rw.read_json(path)
            if job['state']=='regular_started' or (model=='sol' and job['state']=='prepared'):
                regular_openai(path,keys)
            elif job['state']=='prepared':
                api.submit_one(path,keys)
            api.poll_one(path,keys)
            job=rw.read_json(path)
            reserved.update(job['prompt_hashes'])
            jobs.append(api.public_job(job))
            if job['state']=='collected':
                for row in lines(path.parent/'outputs.jsonl'):
                    if row['outcome'] in ('response_with_text','truncated'):
                        roots+=len(windows(row['text'],1000))
            elif not job.get('batch_id') or job['state'].startswith('batch_'):
                raise RuntimeError('Inspect closeout batch: '+str(path)+' '+str(job.get('error',job['state'])))
        gc.save(PUBLIC/(model+'.json'),dict(checked_at=api.now(),genre=genre,target=target,roots=roots,jobs=jobs))
        if any(j['state']!='collected' for j in jobs):
            time.sleep(30)
            continue
        if roots>=target:return
        unused=[b for b in bank if b['assignment_id'] not in reserved]
        if not unused:raise RuntimeError('Need fresh complete-work briefs for '+model)
        count=min(len(unused),math.ceil((target-roots)/2))
        for i in range(0,count,50):
            shard=f'close-{model}-{len(reserved)+i:04}'
            path=su.prepare_job(shard,model,unused[i:min(i+50,count)],config,root=ROOT)
            if model=='sol':
                regular_openai(path,keys)
            else:
                job=api.submit_one(path,keys)
                if not job.get('batch_id'):raise RuntimeError(str(job))

def direct_one(task):
    folder, request, key=task
    cid=request['custom_id']
    dest=folder/'regular'/cid
    dest.mkdir(parents=True,exist_ok=True)
    raw=dest/'response.json'
    if not raw.exists():
        started=dest/'started.json'
        with started.open('x', encoding='utf-8') as stream:
            json.dump({'at':api.now(),'route':'POST /v1/responses','exact_request_body':request['exact_request_body']},stream)
        for attempt in range(5):
            try:
                body=json.loads(api.http('openai','POST','/v1/responses',key,request['exact_request_body'],timeout=600))
                gc.save(raw,body)
                break
            except RuntimeError as error:
                gc.save(dest/'error.json',{'at':api.now(),'error':str(error)})
                if '"http_status": 429' not in str(error) or 'insufficient_quota' in str(error) or attempt==4:raise
                time.sleep(10*(attempt+1))
    return normalized(request,{'response':{'body':rw.read_json(raw)}})

def normalized(request,item):
    return {**{k:request[k] for k in ('custom_id','assignment_id','prompt_sha256','split','genre','requested_model')},
            **api.extract_result('openai',item)}


def luna_topup(keys):
    from prose_detector.review.extraction_capacity import QUOTAS
    audit = rw.read_json(PUBLIC/'selection-audit.json')
    if audit['baseline_returns'].get('luna') != 800:
        raise ValueError('Luna baseline must be complete')
    baseline = [r for shard in ('pilot-12','remainder-788')
                for r in lines(api.ROOT/shard/'luna/outputs.jsonl')]
    bank = su.verified_bank()
    caps = {g:t for g,t in QUOTAS.items() if g not in ('poetry','correspondence')}
    model = rw.read_json(api.REPO_ROOT/'configs/generation_fixed_humans.json')['models']['luna']
    config = {'models':{'luna':{'model':model,'caps':caps}}}

    def fill_genre(genre):
        base = sum(len(windows(r['text'],1000)) for r in baseline if r['genre']==genre)
        target = max(0,QUOTAS[genre]-base)
        briefs = sorted((b for b in bank if b['genre']==genre),
                        key=lambda b:rw.digest('luna-closeout/'+b['assignment_id']))
        while True:
            reserved = set()
            roots = 0
            jobs = []
            for path in sorted(ROOT.glob('luna-'+genre+'-*/luna/job.json')):
                job = rw.read_json(path)
                if job['state']!='collected':
                    regular_openai(path,keys,workers=6)
                    job = rw.read_json(path)
                reserved.update(job['prompt_hashes'])
                jobs.append(api.public_job(job))
                roots += sum(len(windows(r['text'],1000)) for r in lines(path.parent/'outputs.jsonl')
                             if r['outcome'] in ('response_with_text','truncated'))
            missing = max(0,target-roots)
            gc.save(PUBLIC/('luna-'+genre+'.json'),dict(checked_at=api.now(),genre=genre,
                    baseline_roots=base,additional_target=target,new_roots=roots,missing=missing,
                    request_cap=caps[genre],requests=len(reserved),jobs=jobs))
            if not missing or len(reserved)>=caps[genre]:
                return
            unused = [b for b in briefs if b['assignment_id'] not in reserved]
            count = min(50,math.ceil(missing/2),caps[genre]-len(reserved),len(unused))
            if not count:
                raise RuntimeError('Need more unused briefs for '+genre)
            shard = f'luna-{genre}-{len(reserved):04}'
            path = su.prepare_job(shard,'luna',unused[:count],config,root=ROOT)
            regular_openai(path,keys,workers=6)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fill_genre,caps))


def luna(keys, shards=('pilot-12','remainder-788')):
    key=keys['openai']
    for shard in shards:
        if shard not in ('pilot-12', 'remainder-788'):
            raise ValueError('Unknown baseline shard')
        folder=api.ROOT/shard/'luna'
        requests=lines(folder/'requests.jsonl')
        job=rw.read_json(folder/'job.json')
        if job['state']=='collected' and (folder/'outputs.jsonl').exists():continue
        recovered={}
        if job.get('batch_id'):
            endpoint='/v1/batches/'+job['batch_id']
            while True:
                status=json.loads(api.http('openai','GET',endpoint,key))
                gc.save(folder/'regular-switch-receipt.json',status)
                if status['status'] in ('cancelled','completed','expired','failed'):break
                if status['status']!='cancelling':api.http('openai','POST',endpoint+'/cancel',key)
                time.sleep(10)
            for field in ('output_file_id','error_file_id'):
                if status.get(field):
                    raw=api.http('openai','GET','/v1/files/'+status[field]+'/content',key)
                    (folder/(field+'-on-switch.jsonl')).write_bytes(raw)
                    for line in raw.splitlines():
                        item=json.loads(line)
                        if (item.get('response') or {}).get('status_code')==200:
                            recovered[item['custom_id']]=item
            if len(recovered)<status['request_counts']['completed']:
                raise RuntimeError('Partial results unavailable; reconcile before replay')
        requested_ids = {r['custom_id'] for r in requests}
        if not recovered.keys() <= requested_ids or len(requested_ids) != len(requests):
            raise ValueError('Provider IDs differ from saved requests')
        pending=[r for r in requests if r['custom_id'] not in recovered]
        gc.save(PUBLIC/('luna-'+shard+'.json'),dict(at=api.now(),batch_recovered=len(recovered),regular_planned=len(pending)))
        records=[normalized(r,recovered[r['custom_id']]) for r in requests if r['custom_id'] in recovered]
        # Limit outstanding calls and stop dispatch on provider-wide rejection.
        with ThreadPoolExecutor(max_workers=12) as pool:
            for i in range(0,len(pending),12):
                records.extend(pool.map(direct_one,[(folder,r,key) for r in pending[i:i+12]]))
                gc.save_lines(folder/'partial-regular-outputs.jsonl',records)
        raw_items = [*recovered.values()]
        for request in pending:
            cid = request['custom_id']
            raw_items.append({'custom_id':cid,'response':{'status_code':200,'body':rw.read_json(folder/'regular'/cid/'response.json')}})
        gc.save_lines(folder/'results.raw.jsonl',raw_items)
        gc.save_lines(folder/'outputs.jsonl',records)
        job.update(state='collected',route='batch_recovery_and_regular' if recovered else 'regular',
                   collected_at=api.now(),outcomes=dict(Counter(r['outcome'] for r in records)))
        if job.get('batch_id'):
            job['provider_status'] = status['status']
        gc.save(folder/'job.json',job)
        gc.save(PUBLIC/('luna-'+shard+'.json'),dict(at=api.now(),batch_recovered=len(recovered),regular_returns=len(pending),outcomes=job['outcomes']))

if __name__=='__main__':
    keys=api.read_provider_keys(Path.home()/'.env',include_user_environment=True)
    if sys.argv[1]=='luna-topup':luna_topup(keys)
    elif sys.argv[1]=='luna':luna(keys,sys.argv[2:] or ('pilot-12','remainder-788'))
    else:fill(sys.argv[1],keys)
