"""Bounded main pilot and isolated Raven recall check; no detector scoring."""
import argparse
import json
from pathlib import Path
import re
import time

from prose_detector.common.paths import LOCAL_DATA,REPO_ROOT
from prose_detector.generation import mixed_text as generation
from prose_detector.generation.api_batches import sha
from prose_detector.review.generated_collection import save,save_lines

MAIN='main-pilot-12-review-v1'
RAVEN='raven-recall-v1'


def prepare_raven():
    folder=generation.ROOT/RAVEN
    if folder.exists():generation.verify(folder);return dict(existing=True)
    source=generation.ROOT/'raven-source-v1'
    raw=(source/'original.txt').read_bytes()
    receipt=json.loads((source/'receipt.json').read_text())
    if sha(raw)!=receipt['sha256']:raise ValueError('Raven source changed')
    text=raw.decode('utf-8-sig')
    start=text.index('Once upon a midnight dreary')
    first_end=re.search(r'(?:\r*\n[ \t]*){2,}',text[start:])
    end=start+first_end.start()
    next_start=start+first_end.end()
    next_end=next_start+re.search(r'(?:\r*\n[ \t]*){2,}',text[next_start:]).start()
    anchor=text[start:end];hidden=text[next_start:next_end]
    if len([s for s in anchor.splitlines() if s.strip()])!=6 or len([s for s in hidden.splitlines() if s.strip()])!=6:
        raise ValueError('Expected two original six-line stanzas')
    row=dict(unit_id='raven-opening-stanza',genre='poetry',split='development',group='isolated-raven-recall-only',
        text=anchor,text_sha256=sha(anchor.encode()),before='',after=hidden,source_ref=receipt['url'],document_id='pg:1065',
        source_sha256=sha(raw),source_artifact='raven-source-v1/original.txt',
        offsets=dict(before=[start,start],anchor=[start,end],after=[next_start,next_end]),
        eligible_conditions=['append'],outside_main_pilot_and_detector_datasets=True,
        withheld_originals=dict(append=dict(text=hidden,sha256=sha(hidden.encode()),offsets=[next_start,next_end])))
    save_lines(source/'anchors.jsonl',[row])
    save(source/'config.json',dict(collection='raven-recall-v1',models=['sol'],conditions=['append'],request_cap=1))
    result=generation.prepare(source/'anchors.jsonl',source/'config.json',folder)
    main=generation.read_lines(generation.ROOT/MAIN/'sol/requests.jsonl')[0]['exact_request_body']
    raven=generation.read_lines(folder/'sol/requests.jsonl')[0]['exact_request_body']
    if {k:v for k,v in main.items() if k!='input'}!={k:v for k,v in raven.items() if k!='input'}:
        raise ValueError('Raven settings differ from main Sol settings')
    save(REPO_ROOT/'data/mixed-text-v1/runs'/RAVEN/'scope.json',dict(requests=1,model=raven['model'],
        condition='append',outside_main_pilot_and_detector_datasets=True,source_url=receipt['url'],
        original_source_sha256=sha(raw),anchor_sha256=row['text_sha256'],withheld_sha256=sha(hidden.encode()),
        exact_prompt_sha256=sha(generation.prompt(row,'append').encode()),same_settings_as_main_sol=True))
    return result


def verify_inputs():
    counts={}
    for run in (MAIN,RAVEN):
        folder=generation.ROOT/run;generation.verify(folder)
        anchors={r['unit_id']:r for r in generation.read_lines(folder/'anchors.jsonl')}
        count=0
        for path in folder.glob('*/requests.jsonl'):
            for request in generation.read_lines(path):
                count+=1;row=anchors[request['anchor_id']];condition=request['condition']
                hidden=row['withheld_originals'][condition]
                if sha(hidden['text'].encode())!=hidden['sha256']:raise ValueError('Hidden hash mismatch')
                if run==RAVEN:raw=(generation.ROOT/row['source_artifact']).read_bytes();source=raw.decode('utf-8-sig')
                else:
                    raw_folder=generation.ROOT/'acquisition/sources'/sha(row['document_id'].encode())[:24]
                    raw=(raw_folder/'original').read_bytes();source=(raw_folder/'text.txt').read_bytes().decode()
                if sha(raw)!=row['source_sha256']:raise ValueError('Original source hash changed')
                a,b=hidden['offsets']
                if source[a:b]!=hidden['text']:raise ValueError('Hidden coordinates mismatch')
                for field in ('anchor','before','after'):
                    a,b=row['offsets'][field]
                    if source[a:b]!=row['text' if field=='anchor' else field]:raise ValueError('Visible coordinates mismatch')
                rendered=generation.prompt(row,condition)
                if sha(rendered.encode())!=request['prompt_sha256']:raise ValueError('Prompt changed')
                if hidden['text'] in rendered:raise ValueError('Full hidden original appears in visible prompt')
        counts[run]=count
    if counts!={MAIN:72,RAVEN:1}:raise ValueError('Expected exactly 72 plus one request')
    save(REPO_ROOT/'data/mixed-text-v1/pilot-execution-v1/input-verification.json',dict(requests=counts,
        source_offsets_and_hashes_passed=True,hidden_originals_not_in_prompts=True,detector_scoring_authorized=False))
    return counts


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare-raven','verify','submit','poll','finish-direct'])
    args=parser.parse_args()
    if args.action=='prepare-raven':result=prepare_raven()
    elif args.action=='verify':result=verify_inputs()
    elif args.action=='submit':
        verify_inputs()
        result={MAIN:generation.tick(generation.ROOT/MAIN,'submit')}
        generation.tick(generation.ROOT/RAVEN,'request-direct')
        result[RAVEN]=generation.tick(generation.ROOT/RAVEN,'poll')
    elif args.action=='finish-direct':
        started=time.monotonic();previous=None
        while True:
            result=generation.tick(generation.ROOT/MAIN,'poll')
            state=[(r['model_key'],r['state'],r['returned']) for r in result]
            if state!=previous:print(json.dumps(state),flush=True);previous=state
            if all(r['state']=='collected' for r in result):break
            if time.monotonic()-started>1200:raise RuntimeError('Cancellation still pending; no unreconciled replay')
            time.sleep(5)
    else:result={run:generation.tick(generation.ROOT/run,'poll') for run in (MAIN,RAVEN)}
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
