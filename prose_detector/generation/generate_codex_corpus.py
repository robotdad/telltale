"""Fresh-session CLI generation from briefs, with durable per-request capture."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from prose_detector.generation.generate_claude_corpus import FOLDER, briefs_available, write_json
from prose_detector.generation.prompts import render_length_v1
from prose_detector.common.storage import ROOT, check

MODELS={'sol':'gpt-6.2-sol','terra':'gpt-6.1-terra','luna':'gpt-6-luna'}
CLI=ROOT/'codex-runtime/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe'


def recover_completed(job,brief,family,model,destination):
    """Recover a captured completed turn without sending another request."""
    if not (job/'final.txt').exists() or not (job/'events.jsonl').exists():return False
    events=[]
    for line in (job/'events.jsonl').read_text(encoding='utf-8-sig').splitlines():
        try:events.append(json.loads(line))
        except ValueError:pass
    text=(job/'final.txt').read_text(encoding='utf-8-sig')
    if not text.strip() or not any(e.get('type')=='turn.completed' for e in events):return False
    request=json.loads((job/'request.json').read_text(encoding='utf-8'))
    if request['brief']!=brief or request['model']!=model:raise ValueError('Recovery request mismatch')
    receipt_path=job/'receipt.json'
    if receipt_path.exists() and not json.loads(receipt_path.read_text(encoding='utf-8')).get('success'):return False
    tool_items=[e['item'].get('type') for e in events if e.get('type')=='item.completed' and e.get('item',{}).get('type') not in ('agent_message','reasoning')]
    row={k:brief[k] for k in ('id','bundle_id','genre','split')}
    row.update(generator_family=family,requested_model=model,actual_model_verified=False,
        generation_transport='codex-cli',cli_version=request['cli_version'],text=text,attempt=request['attempt'],
        brief_sha256=hashlib.sha256(brief['brief'].encode()).hexdigest(),
        text_sha256=hashlib.sha256(text.encode()).hexdigest(),words=len(text.split()),
        tool_item_types=tool_items,recovered_completed_capture=True,review_status='pending; no training admission')
    write_json(destination,row)
    return True


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--resume-interrupted',action='store_true')
    parser.add_argument('--partition-index',type=int,default=0)
    parser.add_argument('--partitions',type=int,default=3)
    parser.add_argument('--limit',type=int,default=0,help='Optional bounded pilot per model')
    args=parser.parse_args()
    assert 0 <= args.partition_index < args.partitions
    check(200*1024**2)
    briefs=briefs_available()
    expected=set(sorted(briefs)[args.partition_index::args.partitions])
    raw_root=FOLDER/'openai-cli'
    raw_root.mkdir(exist_ok=True)
    work=raw_root/'work'; work.mkdir(exist_ok=True)
    env=os.environ.copy(); env['RUST_LOG']='error'

    def worker(family,model):
        dest=FOLDER/'openai'/family; dest.mkdir(exist_ok=True)
        status_path=FOLDER/'openai'/f'{family}-cli-p{args.partition_index}-status.json'
        status={'family':family,'model':model,'state':'starting','target':len(expected),'pid':os.getpid()}
        generated=0
        for source_id in sorted(expected):
            if (dest/f'{source_id}.json').exists():continue
            if (FOLDER/'claude'/'STOP').exists():
                status['state']='stopped_by_user';break
            brief=briefs[source_id]
            base=raw_root/family/source_id; base.mkdir(parents=True,exist_ok=True)
            attempts=sorted(base.glob('attempt-*'),key=lambda p:int(p.name.split('-')[-1]))
            if attempts and recover_completed(attempts[-1],brief,family,model,dest/f'{source_id}.json'):
                continue
            if attempts and (attempts[-1]/'receipt.json').exists():
                status.update(state='stopped_on_previous_failed_request',source_id=source_id);break
            if attempts and (attempts[-1]/'events.jsonl').exists() and (attempts[-1]/'events.jsonl').stat().st_size:
                previous=attempts[-1]
                try:
                    events=[json.loads(line) for line in (previous/'events.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
                    empty=(not (previous/'final.txt').exists() or not (previous/'final.txt').read_text(encoding='utf-8').strip())
                    empty=empty and all(e.get('type') in ('thread.started','turn.started') for e in events)
                except ValueError:empty=False
                if not (args.resume_interrupted and empty):
                    status.update(state='stopped_on_unreviewed_interrupted_response',source_id=source_id);break
            attempt=len(attempts)+1
            job=base/f'attempt-{attempt}'; job.mkdir()
            prompt=render_length_v1(brief['brief'])
            write_json(job/'request.json',{'brief':brief,'prompt':prompt,'model':model,'attempt':attempt,'cli_version':'0.174.0'})
            status.update(state='generating',source_id=source_id,heartbeat_epoch=time.time())
            write_json(status_path,status)
            started=time.time()
            with (job/'events.jsonl').open('xb') as stdout,(job/'stderr.log').open('xb') as stderr:
                try:
                    proc=subprocess.run([str(CLI),'exec','--model',model,'--sandbox','read-only',
                        '--ephemeral','--ignore-user-config','--skip-git-repo-check','--json',
                        '--output-last-message',str(job/'final.txt'),prompt],input=b'',stdout=stdout,
                        stderr=stderr,env=env,cwd=work,timeout=300)
                    code=proc.returncode
                except subprocess.TimeoutExpired:code='timeout'
            events=[]
            for line in (job/'events.jsonl').read_text(encoding='utf-8-sig').splitlines():
                try:events.append(json.loads(line))
                except ValueError:pass
            text=(job/'final.txt').read_text(encoding='utf-8-sig') if (job/'final.txt').exists() else ''
            success=code==0 and bool(text.strip()) and any(e.get('type')=='turn.completed' for e in events)
            tool_items=[e['item'].get('type') for e in events if e.get('type')=='item.completed' and e.get('item',{}).get('type') not in ('agent_message','reasoning')]
            receipt={'id':source_id,'family':family,'requested_model':model,'exit_code':code,'success':success,
                'seconds':round(time.time()-started,1),'words':len(text.split()),'tool_item_types':tool_items}
            write_json(job/'receipt.json',receipt)
            if not success:
                status.update(state='stopped_on_failed_request',source_id=source_id);break
            row={k:brief[k] for k in ('id','bundle_id','genre','split')}
            row.update(generator_family=family,requested_model=model,actual_model_verified=False,
                generation_transport='codex-cli',cli_version='0.174.0',text=text,attempt=attempt,
                brief_sha256=hashlib.sha256(brief['brief'].encode()).hexdigest(),
                text_sha256=hashlib.sha256(text.encode()).hexdigest(),words=len(text.split()),
                tool_item_types=tool_items,review_status='pending; no training admission')
            write_json(dest/f'{source_id}.json',row)
            generated+=1
            if args.limit and generated>=args.limit:
                status['state']='pilot_complete';break
        else:status['state']='complete'
        status['completed']=len({p.stem for p in dest.glob('long-*.json')} & expected)
        status['heartbeat_epoch']=time.time()
        write_json(status_path,status)
        print(json.dumps(status),flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda pair:worker(*pair),MODELS.items()))


if __name__=='__main__':main()
