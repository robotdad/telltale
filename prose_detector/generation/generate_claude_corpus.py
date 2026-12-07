"""Resumable one-shot Claude generation from shared brief-only requests.

One worker per pinned model. Stops on a failed request; never regenerates prose
to meet exact word counts or detector scores. Writes every raw response directly.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from prose_detector.common.storage import ROOT, check
from prose_detector.generation.prompts import render_length_v1

MODELS = {'opus':'claude-opus-4-8','sonnet':'claude-sonnet-5','haiku':'claude-haiku-4-5-20251001'}
FOLDER = ROOT / 'experiments/length-v1/generation-v1'


def write_json(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(path)


def briefs_available():
    rows = {}
    for path in sorted(FOLDER.glob('briefs-*.jsonl')):
        # Brief writers append concurrently. Parse only complete newline-ended
        # records, so a partial UTF-8 character or JSON line cannot stop workers.
        for line in path.read_bytes().split(b'\n')[:-1]:
            row = json.loads(line)
            if row['id'] in rows:
                raise ValueError('Duplicate source brief ID')
            assert row['brief'].strip() and 'source_text' not in row
            rows[row['id']] = row
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--resume-interrupted', action='store_true')
    parser.add_argument('--models', nargs='+', choices=tuple(MODELS), default=list(MODELS))
    parser.add_argument('--partitions', type=int, choices=(1,2,3), default=1)
    parser.add_argument('--partition-index', type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.partition_index < args.partitions:
        parser.error('partition-index must be within partitions')
    check(200*1024**2)
    out = FOLDER/'claude'
    out.mkdir(exist_ok=True)
    expected_all = {json.loads(l)['id'] for p in FOLDER.glob('briefing-input-*.jsonl') for l in p.read_text(encoding='utf-8').splitlines()}
    assert len(expected_all) == 552
    expected = set(sorted(expected_all)[args.partition_index::args.partitions])
    selected_models = {name:MODELS[name] for name in args.models}
    run_key = f'p{args.partition_index}-'+'-'.join(selected_models)
    config_path = out/f'empty-mcp-{run_key}.json'
    write_json(config_path,{'mcpServers':{}})
    write_json(out/f'run-{run_key}.json',{'pid':os.getpid(),'source_count':len(expected),'models':selected_models,
        'partitions':args.partitions,'partition_index':args.partition_index,
        'policy':'one first attempt per source/model; no content retries; training paused',
        'started_epoch':time.time(),'stop_file':str(out/'STOP')})
    env = os.environ.copy()
    env.pop('CLAUDE_CONFIG_DIR',None)
    env.update({'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC':'1','DISABLE_TELEMETRY':'1','DISABLE_ERROR_REPORTING':'1'})
    cli = r'claude'
    deadline = time.monotonic()+12*3600

    def worker(family, model):
        destination = out/family
        destination.mkdir(exist_ok=True)
        status = {'family':family,'model':model,'target':len(expected),'completed':0,'state':'running'}
        status_path = out/f'{family}-p{args.partition_index}-status.json'
        while time.monotonic()<deadline and not (out/'STOP').exists():
            completed = {p.parent.name for p in destination.glob('*/sample.json')} & expected
            refused = {p.parent.name for p in destination.glob('*/refusal.json')} & expected
            status['completed'] = len(completed)
            status['refused'] = len(refused)
            if completed | refused == expected:
                status['state'] = 'complete';break
            available = briefs_available()
            assert set(available).issubset(expected_all)
            pending = sorted((set(available) & expected)-completed-refused)
            if not pending:
                status['state'] = 'waiting_for_briefs'
                write_json(status_path,status)
                time.sleep(10)
                continue
            source_id = pending[0]
            job = destination/source_id
            sample_destination = job/'sample.json'
            attempt = 1
            if job.exists():
                prior_receipt = job/'receipt.json'
                if prior_receipt.exists():
                    prior = json.loads(prior_receipt.read_text(encoding='utf-8'))
                    if not prior.get('success') and 'violate our Usage Policy' in prior.get('error_message',''):
                        write_json(job/'refusal.json',prior)
                        continue
                previous = job
                while (job/f'attempt-{attempt+1}').exists():
                    attempt += 1
                    previous = job/f'attempt-{attempt}'
                empty_interrupted = (previous/'response.json').exists() and (previous/'response.json').stat().st_size == 0 and not (previous/'receipt.json').exists()
                if args.resume_interrupted and empty_interrupted:
                    attempt += 1
                    job = job/f'attempt-{attempt}'
                else:
                    status.update(state='stopped_on_previous_incomplete_attempt',source_id=source_id)
                    break
            job.mkdir()
            brief = available[source_id]
            prompt = render_length_v1(brief['brief'])
            write_json(job/'request.json',{'brief':brief,'prompt':prompt,'model':model,'attempt':attempt})
            status.update(state='generating',source_id=source_id)
            write_json(status_path,status)
            started = time.time()
            with (job/'response.json').open('xb') as stdout, (job/'stderr.txt').open('xb') as stderr:
                try:
                    result = subprocess.run([cli,'-p',prompt,'--model',model,'--output-format','json','--tools','',
                        '--strict-mcp-config','--mcp-config',str(config_path),'--no-session-persistence'],
                        cwd=out,env=env,stdout=stdout,stderr=stderr,timeout=240)
                    exit_code = result.returncode
                except subprocess.TimeoutExpired:
                    exit_code = 'timeout'
            receipt = {'id':source_id,'family':family,'requested_model':model,'attempt':attempt,
                'exit_code':exit_code,'seconds':round(time.time()-started,1),'success':False}
            try:
                response = json.loads((job/'response.json').read_text(encoding='utf-8-sig'))
                text = response.get('result','')
                receipt.update(resolved_models=list(response.get('modelUsage',{})),words=len(text.split()),
                    success=exit_code==0 and not response.get('is_error') and bool(text))
                if receipt['success']:
                    write_json(sample_destination,{'id':source_id,'bundle_id':brief['bundle_id'],'genre':brief['genre'],
                        'split':brief['split'],'generator_family':family,'requested_model':model,
                        'resolved_models':receipt['resolved_models'],'text':text,'attempt':attempt,
                        'brief_sha256':hashlib.sha256(brief['brief'].encode()).hexdigest(),
                        'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'words':len(text.split()),
                        'review_status':'pending; no training admission'})
                else:
                    receipt['error_message'] = text[:1000]
            except (OSError,ValueError) as error:
                receipt['parse_error'] = str(error)
            write_json(job/'receipt.json',receipt)
            if not receipt['success']:
                if 'violate our Usage Policy' in receipt.get('error_message',''):
                    write_json(job/'refusal.json',receipt)
                    continue
                status.update(state='stopped_on_failed_request',source_id=source_id)
                break
        else:
            status['state'] = 'stopped_by_deadline_or_stop_file'
        status['completed'] = len({p.parent.name for p in destination.glob('*/sample.json')} & expected)
        write_json(status_path,status)
        print(json.dumps(status),flush=True)
        return status
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda pair:worker(*pair),selected_models.items()))
    write_json(out/f'completed-run-{run_key}.json',results)


if __name__=='__main__':
    main()
