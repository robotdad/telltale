"""Full mixed collection: preserve first returns and bound length-only refills."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import time

from prose_detector.common.paths import REPO_ROOT
from prose_detector.generation import mixed_text as mixed, api_batches as api
from prose_detector.generation.mixed_pilot import MAIN
from prose_detector.review.generated_collection import save, save_lines

NAME='full-600-200-v1'
ROOT=mixed.ROOT/NAME
PUBLIC=REPO_ROOT/'data/mixed-text-v1'/NAME
CONFIG=REPO_ROOT/'configs/mixed_text_full.json'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def run_folders():
    return sorted(mixed.ROOT.glob(NAME+'-attempt-*'),key=lambda p:int(p.name.rsplit('-',1)[1]))


def natural_anchor(parent):
    """Use interior verse lines/sentences; indivisible units allow append/prepend."""
    row=dict(parent)
    text=row['text']
    if row['genre']=='poetry':
        boundaries=[m.start() for m in re.finditer(r'[^\r\n]+',text) if m.group().strip()]
        # Omit the first line (often a title) for an interior context when possible.
        boundaries=boundaries[1:] if len(boundaries)>=4 else boundaries
    else:
        boundaries=[0]+[m.end() for m in re.finditer(r'[.!?][\"\u201d\u2019\x27)]*(?:\s+|$)',text)]
        boundaries=sorted(set(b for b in boundaries if b<len(text)))
    if len(boundaries)>=3:
        start=boundaries[0]
        left=boundaries[max(1,len(boundaries)//3)]
        right=boundaries[min(len(boundaries)-1,max(2,2*len(boundaries)//3))]
        base=parent['offsets']['anchor'][0]
        row.update(text=text[left:right],before=text[start:left],after=text[right:],
                   text_sha256=api.sha(text[left:right].encode()),
                   offsets=dict(before=[base+start,base+left],anchor=[base+left,base+right],
                                after=[base+right,base+len(text)]))
    row['eligible_conditions']=['append','prepend']+(['infill'] if row['before'].strip() and row['after'].strip() else [])
    return row


def assess(anchor,condition,output,window=200):
    """Length selection only; content/copying/fidelity never trigger rerolls."""
    if output['text_sha256']!=api.sha(output['text'].encode()):
        raise ValueError('Output hash changed')
    if not output['text'].strip() or output['outcome'] not in ('response_with_text','truncated'):
        return dict(status='review_non_length_outcome',outcome=output['outcome'],ai_words=0)
    doc=mixed.assemble(anchor,condition,output['text'])
    ai_words=len(output['text'].split())
    human_words=sum(len(doc['text'][s['start']:s['end']].split()) for s in doc['spans'] if s['origin']=='human')
    words=human_words+ai_words
    return dict(status='eligible' if words>=window else 'length_shortfall',
                ai_words=ai_words,human_words=human_words,assembled_words=words,
                supports_200_window=words>=200,supports_500_window=words>=500,
                supports_pure_ai_200_window=ai_words>=200,
                assembled_sha256=doc['text_sha256'],output_sha256=output['text_sha256'])


def prepare():
    if ROOT.exists():
        verify()
        return report()
    config=load(CONFIG)
    if not config['execution_authorized'] or config['max_total_attempts_per_case']!=3:
        raise ValueError('Missing bounded execution authorization')
    human=REPO_ROOT/'data/collections'/config['human_collection']
    source=mixed.ROOT/'humans-600-v1.1/anchors.jsonl'
    freeze=load(human/'freeze.json')
    if api.sha(source.read_bytes())!=freeze['private_anchors_sha256']:
        raise ValueError('Frozen human manifest changed')
    parents=mixed.read_lines(source)
    if len(parents)!=600:raise ValueError('Expected frozen 600 anchors')
    pilot=mixed.ROOT/MAIN
    mixed.verify(pilot)
    pilots=mixed.read_lines(pilot/'anchors.jsonl')
    by_parent={r['parent_unit_id']:r for r in pilots}
    if len(by_parent)!=12:raise ValueError('Expected 12 distinct pilot parents')
    rows=[]
    for parent in parents:
        if parent['unit_id'] in by_parent:
            row=dict(by_parent[parent['unit_id']])
            row.setdefault('eligible_conditions',list(mixed.CONDITIONS))
        else:
            row=natural_anchor(parent) if parent['genre'] in ('poetry','correspondence') else dict(parent)
            row['parent_unit_id']=parent['unit_id']
            row['parent_collection_id']=config['human_collection']
            row['eligible_conditions']=row.get('eligible_conditions',list(mixed.CONDITIONS))
            row['withheld_originals']={c:dict(text=row[field],sha256=api.sha(row[field].encode()),offsets=row['offsets'][offset])
                for c,field,offset in [('append','after','after'),('prepend','before','before'),('infill','text','anchor')]
                if row[field].strip()}
        mixed.checked_anchor(row)
        # Independently reconstruct each visible and hidden field from saved source.
        folder=mixed.ROOT/'acquisition/sources'/api.sha(row['document_id'].encode())[:24]
        raw=(folder/'original').read_bytes();text=(folder/'text.txt').read_bytes().decode('utf-8')
        if api.sha(raw)!=row['source_sha256']:raise ValueError('Source original changed')
        if api.sha((folder/'text.txt').read_bytes())!=row['decoded_text_sha256']:raise ValueError('Decoded source changed')
        for field,offset in [('text','anchor'),('before','before'),('after','after')]:
            a,b=row['offsets'][offset]
            if text[a:b]!=row[field]:raise ValueError('Source coordinates changed')
        rows.append(row)
    ROOT.mkdir(parents=True)
    save(ROOT/'config.json',config)
    save_lines(ROOT/'anchors.jsonl',rows)
    cases=[]
    for r in rows:
        for key in config['models']:
            for condition in r['eligible_conditions']:
                cases.append(dict(case_id=key+':'+r['parent_unit_id']+':'+condition,
                    model_key=key,anchor_id=r['unit_id'],parent_unit_id=r['parent_unit_id'],
                    condition=condition,genre=r['genre'],split=r['split'],
                    first_run=MAIN if r['parent_unit_id'] in by_parent else NAME+'-attempt-1'))
    save_lines(ROOT/'cases.jsonl',cases)
    save(ROOT/'scope.json',dict(at=api.now(),human_collection=config['human_collection'],anchors=600,
        cases=len(cases),reused_pilot_cases=72,new_initial_requests=len(cases)-72,
        maximum_attempts=3,maximum_total_requests_including_pilot=3*len(cases),
        human_freeze_sha256=api.sha((human/'freeze.json').read_bytes()),
        source_manifest_sha256=api.sha(source.read_bytes()),
        artifact_hashes={p.name:api.sha(p.read_bytes()) for p in [ROOT/'config.json',ROOT/'anchors.jsonl',ROOT/'cases.jsonl']}))
    return report()


def verify():
    scope=load(ROOT/'scope.json')
    for p,h in scope['artifact_hashes'].items():
        if api.sha((ROOT/p).read_bytes())!=h:raise ValueError('Full collection artifact changed: '+p)
    for folder in sorted(ROOT.glob('extension-*')):
        receipt=load(folder/'freeze.json')
        for p,h in receipt['artifact_hashes'].items():
            if api.sha((folder/p).read_bytes())!=h:raise ValueError('Model extension artifact changed: '+p)
    return scope


def collection_config():
    config=load(ROOT/'config.json')
    for folder in sorted(ROOT.glob('extension-*')):
        addition=load(folder/'config.json')['additional_model_keys']
        if set(config['models']) & set(addition):raise ValueError('Model extension duplicates existing model')
        config['models']+=addition
    return config


def extend_models():
    """Append authorized model cases without modifying any frozen base artifact."""
    with mixed.owner(ROOT):
        verify()
        current=collection_config();desired=load(CONFIG)
        if {k:v for k,v in current.items() if k!='models'}!={k:v for k,v in desired.items() if k!='models'}:
            raise ValueError('A model extension cannot change the collection protocol')
        if not set(current['models'])<=set(desired['models']):raise ValueError('Cannot remove active models')
        added=[k for k in desired['models'] if k not in current['models']]
        if not added:return report()
        for key in added:
            if mixed.role(key)!='primary_candidate':raise ValueError('Only current primary models can be added')
        anchors=mixed.read_lines(ROOT/'anchors.jsonl')
        cases=[dict(case_id=key+':'+r['parent_unit_id']+':'+condition,model_key=key,
                    anchor_id=r['unit_id'],parent_unit_id=r['parent_unit_id'],condition=condition,
                    genre=r['genre'],split=r['split'],first_run=NAME+'-attempt-'+str(1+len(run_folders())))
               for r in anchors for key in added for condition in r['eligible_conditions']]
        if len({c['case_id'] for c in cases})!=len(cases):raise ValueError('Duplicate extension case')
        folder=ROOT/('extension-'+str(1+len(list(ROOT.glob('extension-*')))))
        folder.mkdir()
        save(folder/'config.json',dict(at=api.now(),additional_model_keys=added,
            authorization='User approved adding all four remaining current primary models, 6 December 2026'))
        save_lines(folder/'cases.jsonl',cases)
        save(folder/'freeze.json',dict(at=api.now(),additional_cases=len(cases),
            base_anchor_sha256=api.sha((ROOT/'anchors.jsonl').read_bytes()),
            artifact_hashes={p.name:api.sha(p.read_bytes()) for p in [folder/'config.json',folder/'cases.jsonl']}))
        save(PUBLIC/(folder.name+'-receipt.json'),load(folder/'freeze.json')|load(folder/'config.json'))
        return report()


def ledger():
    verify()
    anchors={r['unit_id']:r for r in mixed.read_lines(ROOT/'anchors.jsonl')}
    cases=mixed.read_lines(ROOT/'cases.jsonl')
    for folder in sorted(ROOT.glob('extension-*')):cases+=mixed.read_lines(folder/'cases.jsonl')
    if len({c['case_id'] for c in cases})!=len(cases):raise ValueError('Duplicate case across model extensions')
    attempts={c['case_id']:[] for c in cases}
    lookup={(c['model_key'],c['anchor_id'],c['condition']):c for c in cases}
    for name in [MAIN,*[p.name for p in run_folders()]]:
        folder=mixed.ROOT/name
        mixed.verify(folder)
        for path in sorted(folder.glob('*/job.json')):
            requests=mixed.read_lines(path.parent/'requests.jsonl')
            outputs=mixed.read_lines(path.parent/'outputs.jsonl') if (path.parent/'outputs.jsonl').exists() else []
            by_id={r['custom_id']:r for r in outputs}
            if len(by_id)!=len(outputs) or not set(by_id)<={r['custom_id'] for r in requests}:
                raise ValueError('Duplicate or unknown returned request ID')
            job=load(path)
            if job['state']=='collected' and len(by_id)!=len(requests):
                raise ValueError('Collected batch is missing outcomes; reconcile before retrying')
            for req in requests:
                c=lookup[(path.parent.name,req['anchor_id'],req['condition'])]
                a=dict(run=name,custom_id=req['custom_id'],requested_model=req['requested_model'],
                       prompt_sha256=req['prompt_sha256'],status='pending')
                if any(prior['prompt_sha256']!=a['prompt_sha256'] or prior['requested_model']!=a['requested_model']
                       for prior in attempts[c['case_id']]):
                    raise ValueError('Length retry changed the original prompt or requested model')
                if req['custom_id'] in by_id:
                    output=by_id[req['custom_id']]
                    if output['prompt_sha256']!=req['prompt_sha256'] or output['requested_model']!=req['requested_model']:
                        raise ValueError('Request/response identity mismatch')
                    a.update(assess(anchors[c['anchor_id']],c['condition'],output))
                attempts[c['case_id']].append(a)
    return cases,attempts,anchors


def disposition(attempts):
    if len(attempts)>3:raise ValueError('Three-attempt case cap exceeded')
    if any(a['status']=='pending' for a in attempts):return 'pending'
    if any(a['status']=='eligible' for a in attempts):return 'eligible'
    if any(a['status']=='review_non_length_outcome' for a in attempts):return 'review_non_length_outcome'
    if len(attempts)==3:return 'review_persistent_length_shortfall'
    return 'needs_attempt'



def retry_candidates(cases,attempts):
    """A model's pending requests hold only that model's next length-refill batch."""
    pending_models={c['model_key'] for c in cases if disposition(attempts[c['case_id']])=='pending'}
    closed=closed_short_genres()
    return [c for c in cases if c['model_key'] not in pending_models
            and c.get('genre') not in closed
            and disposition(attempts[c['case_id']])=='needs_attempt']


def closed_short_genres():
    path=ROOT/'length-closeout.json'
    return set(load(path)['no_further_generation_genres']) if path.exists() else set()


def case_disposition(case,attempts,closed=None):
    status=disposition(attempts)
    if closed is None:closed=closed_short_genres()
    if case.get('genre') in closed and status in ('needs_attempt','review_persistent_length_shortfall'):
        return 'retained_short_form'
    return status


def report():
    cases,attempts,_=ledger()
    closed=closed_short_genres()
    rows=[c|dict(attempts=attempts[c['case_id']],status=case_disposition(c,attempts[c['case_id']],closed)) for c in cases]
    save_lines(PUBLIC/'cases.jsonl',rows)
    config=collection_config();roster=load(REPO_ROOT/'configs/generation_fixed_humans.json')['models']
    scope=load(ROOT/'scope.json')
    scope.update(cases=len(cases),new_initial_requests=len(cases)-72,maximum_total_requests_including_pilot=3*len(cases),
                 model_extensions=[load(p/'freeze.json') for p in sorted(ROOT.glob('extension-*'))])
    summary=dict(at=api.now(),scope=scope,statuses=dict(Counter(r['status'] for r in rows)),
        batches=[api.public_job(load(p)) for p in sorted(mixed.ROOT.glob(NAME+'-attempt-*/*/job.json'))],
        attempts_reserved=sum(len(r['attempts']) for r in rows),
        outcomes_retained=sum(a['status']!='pending' for r in rows for a in r['attempts']),
        by_model=[dict(requested_model_id=roster[key],cases=sum(r['model_key']==key for r in rows),
            statuses=dict(Counter(r['status'] for r in rows if r['model_key']==key))) for key in config['models']],
        primary_window_words=200,comparison_window_words=500,detector_scoring_performed=False)
    save(PUBLIC/'status.json',summary)
    save_lines(PUBLIC/'review-queue.jsonl',[r for r in rows if r['status'].startswith('review_')])
    text=['# Full mixed collection: execution record','',
        'Primary window: 200 words. Comparison: 500 words where supported. No 1,000-word requirement.',
        'Length eligibility measures the assembled human+AI document, not a minimum AI span. Short inserts remain eligible in sufficiently long documents.',
        'Every first attempt and retry is retained. At most three total attempts per model/anchor/condition, including reused pilot responses. Retry only assembled-document shortness, never fidelity, copying, detector scores or absence of 500-word coverage. Non-length failures go to review.','',
        '| Requested model ID | Cases | Eligible | Pending | Needs attempt | Retained short forms | Review |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for r in summary['by_model']:
        s=r['statuses'];text.append(f'| {r["requested_model_id"]} | {r["cases"]} | {s.get("eligible",0)} | {s.get("pending",0)} | {s.get("needs_attempt",0)} | {s.get("retained_short_form",0)} | {sum(v for k,v in s.items() if k.startswith("review_"))} |')
    text+=['',f'Reserved attempts: {summary["attempts_reserved"]}. Retained outcomes: {summary["outcomes_retained"]}.',
           'See cases.jsonl for attempt lineage and review-queue.jsonl for persistent length shortfalls and other failures. Source-bearing prompts and returns remain in ignored local-data/. Detector scoring has not started.','']
    (PUBLIC/'REPORT.md').write_text('\n'.join(text),encoding='utf-8')
    return summary


def advance():
    """Advance each model independently after its accepted requests reconcile."""
    with mixed.owner(ROOT):
        verify()
        for folder in run_folders():
            mixed.tick(folder,'poll')
            for path in folder.glob('*/job.json'):
                job=load(path)
                if job['state'] not in ('prepared','submitted','processing','collected','direct_background_pending','direct_background_running','direct_background_failed'):
                    raise RuntimeError('Review transport state before continuing: '+job['state'])
                if job.get('submitted_at'):
                    from datetime import datetime,timezone
                    hours=(datetime.now(timezone.utc)-datetime.fromisoformat(job['submitted_at'])).total_seconds()/3600
                    if job['state'] not in ('collected','direct_background_pending','direct_background_running','direct_background_failed') and hours>=6:raise RuntimeError('Six-hour straggler requires reconciliation/review')
        cases,attempts,anchors=ledger()
        # Resume prepared reservations without replaying accepted jobs. Pending work
        # on another model must not hold this model's measured length refills.
        for folder in run_folders():
            mixed.tick(folder,'submit')
        needed=retry_candidates(cases,attempts)
        if needed:
            number=1+len(list(mixed.ROOT.glob(NAME+'-attempt-*')))
            # Different cases may have reused pilots. Their cap is ledger-based, not round number.
            folder=mixed.ROOT/(NAME+'-attempt-'+str(number))
            staging=ROOT/('stage-'+str(number));staging.mkdir()
            # Each model gets its own row eligibility, avoiding unnecessary counterpart retries.
            by_model={}
            for c in needed:by_model.setdefault(c['model_key'],[]).append(c)
            folder.mkdir()
            all_anchors={};all_hashes={}
            for key,selected in by_model.items():
                selected_rows=[]
                for ident in sorted({c['anchor_id'] for c in selected}):
                    row=dict(anchors[ident]);row['eligible_conditions']=[c['condition'] for c in selected if c['anchor_id']==ident]
                    selected_rows.append(row);all_anchors[ident]=anchors[ident]
                source=staging/(key+'-anchors.jsonl');save_lines(source,selected_rows)
                config=staging/(key+'-config.json');save(config,dict(collection=collection_config()['collection'],models=[key],conditions=list(mixed.CONDITIONS),request_cap=len(selected)))
                temp=staging/key;mixed.prepare(source,config,temp)
                job_path=temp/key/'job.json';job=load(job_path);job['shard']=folder.name;save(job_path,job)
                (temp/key).rename(folder/key)
            save_lines(folder/'anchors.jsonl',all_anchors.values())
            save(folder/'config.json',collection_config())
            for p in [folder/'anchors.jsonl',folder/'config.json',*folder.glob('*/requests.jsonl'),*folder.glob('*/payload.json')]:
                all_hashes[p.relative_to(folder).as_posix()]=api.sha(p.read_bytes())
            save(folder/'artifact-hashes.json',all_hashes)
            # Freeze all reservations before either provider can receive a request.
            report()
            mixed.tick(folder,'submit')
        return report()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','extend-models','advance','status','watch'])
    args=p.parse_args()
    if args.action=='prepare':result=prepare()
    elif args.action=='extend-models':result=extend_models()
    elif args.action=='status':result=report()
    elif args.action=='advance':result=advance()
    else:
        while True:
            try:result=advance()
            except Exception as error:
                save(PUBLIC/'supervisor-stop.json',dict(at=api.now(),error=str(error),action='review before resuming; no automatic transport replay'))
                raise
            if not any(result['statuses'].get(k,0) for k in ('pending','needs_attempt')):break
            time.sleep(60)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
