"""CPU-only validation of completed model cohorts; never score a detector."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
import json
from pathlib import Path
import statistics

from prose_detector.generation import mixed_collection as collection,mixed_text as generation
from prose_detector.review import mixed_copying as copying
from prose_detector.common.paths import REPO_ROOT
from prose_detector.review.generated_collection import save,save_lines

PRIVATE=collection.ROOT/'validation-completed-v1'
PUBLIC=collection.PUBLIC/'validation-completed-v1'


def implementation():
    paths=['prose_detector/review/validate_mixed.py','prose_detector/review/mixed_copying.py',
           'prose_detector/review/TokenNearMatch.cs','scripts/windows/check-token-near.ps1']
    return {p:collection.api.sha((REPO_ROOT/p).read_bytes()) for p in paths}


def algorithms_match(recorded):
    # Scheduler/report extensions may change this module; copying algorithms must not.
    omit='prose_detector/review/validate_mixed.py'
    return {k:v for k,v in recorded.items() if k!=omit}=={k:v for k,v in implementation().items() if k!=omit}


def distribution(values):
    return dict(min=min(values),median=statistics.median(values),max=max(values)) if values else None


def prepare(extend=False,refresh=False):
    prior=collection.load(PRIVATE/'snapshot.json') if (PRIVATE/'snapshot.json').exists() else None
    if prior and not (extend or refresh):return status()
    cases,attempts,anchors=collection.ledger()
    keys=collection.collection_config()['models']
    complete=[key for key in keys if all(collection.case_disposition(c,attempts[c['case_id']]) not in ('pending','needs_attempt')
                for c in cases if c['model_key']==key)]
    if not complete:raise ValueError('No completed model cohorts available')
    if prior:
        if complete==prior['models'] and not refresh:return status()
        if not set(prior['models'])<=set(complete) or not algorithms_match(prior['implementation']):
            raise ValueError('Model extension requires unchanged copying algorithms and retained completed cohorts')
        name='models-'+str(len(prior['models']))
        if refresh:name+='-refresh-'+collection.api.now().replace(':','').replace('.','')
        for base,names in [(PRIVATE,['snapshot.json','selected-cases.jsonl']),(PUBLIC,['scope.json','lengths.json','summary.json','REPORT.md'])]:
            history=base/'history'/name;history.mkdir(parents=True,exist_ok=False)
            for filename in names:(history/filename).write_bytes((base/filename).read_bytes())
    # Verify original source bytes and exact derived coordinates independently.
    for anchor in anchors.values():
        source=generation.ROOT/'acquisition/sources'/collection.api.sha(anchor['document_id'].encode())[:24]
        if collection.api.sha((source/'original').read_bytes())!=anchor['source_sha256']:raise ValueError('Original source changed')
        raw=(source/'text.txt').read_bytes()
        if collection.api.sha(raw)!=anchor['decoded_text_sha256']:raise ValueError('Decoded source changed')
        text=raw.decode('utf-8')
        for field,offset in [('text','anchor'),('before','before'),('after','after')]:
            a,b=anchor['offsets'][offset]
            if text[a:b]!=anchor[field]:raise ValueError('Source coordinate reconstruction failed')
    lengths=[];selected=[]
    roster=collection.load(REPO_ROOT/'configs/generation_fixed_humans.json')['models']
    for case in cases:
        if case['model_key'] not in complete:continue
        aa=attempts[case['case_id']]
        chosen=next((a for a in aa if a['status']=='eligible'),None)
        if chosen is None:chosen=next((a for a in aa if a.get('ai_words',0)>0),None)
        selected.append(case|dict(attempts=aa,selected_attempt=chosen,
            selection_rule='first length-eligible return; otherwise first nonempty retained return'))
    for key in complete:
        for genre in sorted({r['genre'] for r in selected if r['model_key']==key}):
            rows=[r for r in selected if r['model_key']==key and r['genre']==genre]
            first=[r['attempts'][0] for r in rows];chosen=[r['selected_attempt'] for r in rows if r['selected_attempt']]
            lengths.append(dict(requested_model_id=roster[key],model_key=key,genre=genre,cases=len(rows),
                all_attempts=sum(len(r['attempts']) for r in rows),
                first_ai_words=distribution([a.get('ai_words',0) for a in first]),
                selected_ai_words=distribution([a['ai_words'] for a in chosen]),
                selected_document_words=distribution([a['assembled_words'] for a in chosen]),
                supports_200=sum(a['assembled_words']>=200 for a in chosen),
                supports_500=sum(a['assembled_words']>=500 for a in chosen),
                retained_below_200=sum(a['assembled_words']<200 for a in chosen)))
    tasks=[]
    for folder in [generation.ROOT/collection.MAIN,*collection.run_folders()]:
        generation.verify(folder)
        for key in complete:
            path=folder/key/'job.json'
            if not path.exists():continue
            if collection.load(path)['state']!='collected':raise ValueError('Model is not fully collected')
            tasks.append(dict(run=folder.name,model_key=key,requested_model_id=roster[key],
                input_hashes={str(p.relative_to(generation.ROOT)):collection.api.sha(p.read_bytes())
                    for p in [folder/'anchors.jsonl',path,path.parent/'requests.jsonl',path.parent/'outputs.jsonl']}))
    save_lines(PRIVATE/'selected-cases.jsonl',selected)
    save(PRIVATE/'snapshot.json',dict(at=collection.api.now(),models=complete,tasks=tasks,implementation=implementation(),
        source_anchors_reconstructed=600,selected_cases_sha256=collection.api.sha((PRIVATE/'selected-cases.jsonl').read_bytes())))
    save(PUBLIC/'lengths.json',dict(at=collection.api.now(),slices=lengths))
    save(PUBLIC/'scope.json',dict(at=collection.api.now(),requested_model_ids=[roster[k] for k in complete],
        completed_model_cases=len(selected),tasks=tasks,source_anchors_reconstructed=600,
        exclusions='Pending model cohorts and separate Raven recall control',implementation=implementation()))
    if prior:
        receipt_name=('refresh-'+name if refresh else 'extension-to-'+str(len(complete))+'-models')+'.json'
        save(PUBLIC/receipt_name,dict(at=collection.api.now(),
            previous_models=prior['models'],models=complete,reused_algorithm_receipts=True,
            copying_algorithms_unchanged=True,previous_snapshot_sha256=collection.api.sha((PRIVATE/'history'/name/'snapshot.json').read_bytes()),
            current_snapshot_sha256=collection.api.sha((PRIVATE/'snapshot.json').read_bytes())))
    save(PUBLIC/'detector-scoring-gate.json',dict(detector_scoring_started=False,
        requires_user_review_of_copying_and_lengths=True,unreviewed_copying_flags_block_scoring=True))
    return status()


def task_paths(task):
    relative=Path(task['model_key'])/task['run']
    return PRIVATE/relative,PUBLIC/relative


def check_task(task):
    private,public=task_paths(task)
    if (private/'receipt.json').exists():
        receipt=collection.load(private/'receipt.json')
        if receipt['inputs']!=task['input_hashes'] or not algorithms_match(receipt['implementation']):
            raise ValueError('Cached validation inputs or implementation changed')
        return receipt
    for p,h in task['input_hashes'].items():
        if collection.api.sha((generation.ROOT/p).read_bytes())!=h:raise ValueError('Validation input changed: '+p)
    folder=generation.ROOT/task['run'];key=task['model_key']
    anchors={r['unit_id']:r for r in generation.read_lines(folder/'anchors.jsonl')}
    requests=generation.read_lines(folder/key/'requests.jsonl');outputs=generation.read_lines(folder/key/'outputs.jsonl')
    if len(requests)!=len(outputs) or {r['custom_id'] for r in requests}!={r['custom_id'] for r in outputs}:
        raise ValueError('Missing or duplicate request/response IDs')
    for request in requests:
        expected=generation.prompt(anchors[request['anchor_id']],request['condition'])
        body=request['exact_request_body']
        prompt=body['messages'][0]['content'] if body['model'].startswith('claude-') else body['input']
        if expected!=prompt or collection.api.sha(expected.encode())!=request['prompt_sha256']:
            raise ValueError('Exact provider prompt reconstruction failed')
        if body['model']!=task['requested_model_id'] or request['requested_model']!=task['requested_model_id']:
            raise ValueError('Requested model identity mismatch')
    records=copying.analyze(folder,model_keys=[key],destination=private,public_destination=public)
    receipt=dict(at=collection.api.now(),inputs=task['input_hashes'],implementation=implementation(),
        run=task['run'],requested_model_id=task['requested_model_id'],returned=len(records),
        provenance_passed=True,withheld_flags=sum(r['withheld_flag'] for r in records),
        visible_flags=sum(r['visible_flag'] for r in records),
        short_returns_requiring_review=sum(r['short_return_review'] for r in records),
        results_sha256=collection.api.sha((private/'results.private.jsonl').read_bytes()))
    save(private/'receipt.json',receipt);save(public/'receipt.json',receipt)
    return receipt


def status():
    snapshot=collection.load(PRIVATE/'snapshot.json')
    lengths=collection.load(PUBLIC/'lengths.json')['slices']
    selected=generation.read_lines(PRIVATE/'selected-cases.jsonl')
    receipts=[];records=[]
    for task in snapshot['tasks']:
        private,public=task_paths(task)
        if not (private/'receipt.json').exists():continue
        receipts.append(collection.load(private/'receipt.json'))
        records.extend(r|dict(run=task['run']) for r in generation.read_lines(private/'results.private.jsonl'))
    summary=dict(at=collection.api.now(),tasks_total=len(snapshot['tasks']),tasks_completed=len(receipts),
        source_anchors_reconstructed=600,provenance_tasks_passed=len(receipts),
        returned_attempts_checked=len(records),withheld_flags=sum(r['withheld_flag'] for r in records),
        visible_flags=sum(r['visible_flag'] for r in records),copying_flags_adjudicated=False,
        detector_scoring_started=False,length_slices=lengths)
    save(PUBLIC/'summary.json',summary)
    flags=[r for r in records if r['withheld_flag'] or r['visible_flag'] or r['short_return_review']]
    save_lines(PUBLIC/'copying-review-queue.jsonl',flags)
    lines=['# Completed-model validation: copying and lengths','',
        'CPU-only source/prompt/response checks and exact/near copying diagnostics. No detector scoring.',
        f'Copying tasks completed: {len(receipts)}/{len(snapshot["tasks"])}. Flag counts below are candidates, not adjudicated copying rates.',
        'All returned attempts are retained. Lengths select the first eligible return, otherwise the first nonempty short return; first-attempt distributions remain in lengths.json.','',
        '| Requested model ID | Cases | Supports 200-word document | Supports 500-word document | Retained shorter documents | Copying attempts checked | Hidden flags | Visible flags |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for key in snapshot['models']:
        slices=[r for r in lengths if r['model_key']==key];rs=[r for r in records if r['model_key']==key]
        lines.append(f'| {slices[0]["requested_model_id"]} | {sum(r["cases"] for r in slices)} | {sum(r["supports_200"] for r in slices)} | {sum(r["supports_500"] for r in slices)} | {sum(r["retained_below_200"] for r in slices)} | {len(rs)} | {sum(r["withheld_flag"] for r in rs)} | {sum(r["visible_flag"] for r in rs)} |')
    lines+=['','| Requested model ID | Genre | Cases | AI words median (min-max) | >=200 document words | >=500 document words | Retained <200 |',
        '| --- | --- | ---: | --- | ---: | ---: | ---: |']
    for r in lengths:
        n=r['selected_ai_words'];label=f'{n["median"]:g} ({n["min"]}-{n["max"]})' if n else 'none'
        lines.append(f'| {r["requested_model_id"]} | {r["genre"]} | {r["cases"]} | {label} | {r["supports_200"]} | {r["supports_500"]} | {r["retained_below_200"]} |')
    lines+=['','Hidden-original and visible-context flags are separate. Every copying flag and <12-token return remains queued for review; a flag is not automatically confirmed copying. All first attempts and retries remain private, including short poems/letters. No copying, fidelity or length regeneration is authorized for those categories.','']
    (PUBLIC/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    return summary


def run():
    with generation.owner(PRIVATE):
        snapshot=collection.load(PRIVATE/'snapshot.json')
        if snapshot['implementation']!=implementation():raise ValueError('Validation implementation changed after snapshot')
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(check_task,t) for t in snapshot['tasks']]
            for future in as_completed(futures):
                future.result();status()
        return status()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','extend','refresh','run','status'])
    args=parser.parse_args()
    try:result=prepare(extend=args.action=='extend',refresh=args.action=='refresh') if args.action in ('prepare','extend','refresh') else run() if args.action=='run' else status()
    except Exception as error:
        save(PUBLIC/'validation-error.json',dict(at=collection.api.now(),error=str(error),detector_scoring_started=False));raise
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
