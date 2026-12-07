"""Freeze mixed-document fixtures, run the backend unchanged, retain diagnostics."""
import argparse
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import time

from .registry import Registry,file_sha
from .service import DetectorBackend
from .scanner import document,digest


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def lines(path):return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines() if s.strip()]


def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8');temp.replace(path)


def save_lines(path,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows),encoding='utf-8')


def prepare(root):
    from prose_detector.generation import mixed_collection as c
    from prose_detector.common.paths import REPO_ROOT
    if root.exists():raise FileExistsError('Preserve prior benchmark fixtures')
    cases,attempts,anchors=c.ledger()
    if any(c.disposition(attempts[r['case_id']])=='pending' for r in cases):raise ValueError('Collect all generation before freezing tests')
    root.mkdir(parents=True)
    outputs={};rows=[];controls={};missing=[]
    copies={}
    validation=c.PUBLIC/'validation-completed-v1'
    for path in validation.glob('*/*/copying-results.jsonl'):
        for r in lines(path):copies[(path.parent.name,r['model_key'],r['custom_id'])]=r
    splits={'development','internal_test','source_challenge'}
    for case in cases:
        if case['split'] not in splits:continue
        aa=attempts[case['case_id']]
        selected=next((a for a in aa if a['status']=='eligible'),None) or next((a for a in aa if a.get('ai_words',0)>0),None)
        anchor=anchors[case['anchor_id']];condition=case['condition']
        control_key=(case['parent_unit_id'],condition)
        if control_key not in controls:
            original=anchor.get('withheld_originals',{}).get(condition,{}).get('text')
            if original:
                control=c.mixed.assemble(anchor,condition,original)
                controls[control_key]=dict(id='human:'+case['parent_unit_id']+':'+condition,kind='human',
                    genre=case['genre'],split=case['split'],condition=condition,group=anchor['group'],
                    parent_unit_id=case['parent_unit_id'],text=control['text'],text_sha256=control['text_sha256'],
                    spans=[s|dict(origin='human') if s['origin']=='ai' else s for s in control['spans']],
                    generator=None,copying_status='human_control',ai_words=0)
        if selected is None:
            missing.append(case['case_id']);continue
        source=(selected['run'],case['model_key'])
        if source not in outputs:outputs[source]={r['custom_id']:r for r in lines(c.mixed.ROOT/source[0]/source[1]/'outputs.jsonl')}
        returned=outputs[source][selected['custom_id']]
        if digest(returned['text'])!=selected['output_sha256']:raise ValueError('Selected output hash changed')
        diagnostic=copies.get((source[0],source[1],selected['custom_id']))
        copying_status=('overlap_candidate' if diagnostic['withheld_flag'] or diagnostic['visible_flag'] else 'no_overlap_flag') if diagnostic else 'pending_check'
        assembled=c.mixed.assemble(anchor,condition,returned['text'])
        common={k:case[k] for k in ('genre','split','condition','parent_unit_id')}
        common.update(group=anchor['group'],generator=selected['requested_model'],copying_status=copying_status,
                      ai_words=len(returned['text'].split()),selected_run=source[0],selected_custom_id=selected['custom_id'])
        rows.append(common|dict(id='mixed:'+case['case_id'],kind='mixed',text=assembled['text'],text_sha256=assembled['text_sha256'],spans=assembled['spans']))
        rows.append(common|dict(id='ai:'+case['case_id'],kind='ai',text=returned['text'],text_sha256=returned['text_sha256'],
            spans=[dict(origin='ai',start=0,end=len(returned['text']))]))
    rows+=list(controls.values())
    rows.sort(key=lambda r:r['id'])
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate fixture IDs')
    group_splits={}
    for r in rows:
        if group_splits.setdefault(r['group'],r['split'])!=r['split']:raise ValueError('Source component crosses test partitions')
    save_lines(root/'documents.jsonl',rows)
    # Six development pairs: one generator/genre, rotating append/prepend/infill.
    genres=sorted({r['genre'] for r in rows});generators=list(dict.fromkeys(a['requested_model'] for aa in attempts.values() for a in aa))
    pilot=[]
    for i,genre in enumerate(genres):
        condition=('append','prepend','infill')[i%3];generator=generators[i%len(generators)]
        options=[r for r in rows if r['kind']=='mixed' and r['split']=='development' and r['genre']==genre and r['condition']==condition and r['generator']==generator]
        chosen=min(options,key=lambda r:digest('pilot:'+r['id']))
        pilot.append(chosen)
        pilot.append(next(r for r in rows if r['id']=='ai:'+chosen['id'].removeprefix('mixed:')))
        pilot.append(controls[(chosen['parent_unit_id'],condition)])
    save_lines(root/'pilot.jsonl',pilot)
    (root/'registry.json').write_bytes((REPO_ROOT/'configs/detector_registry.json').read_bytes())
    protocol=dict(protocol_version='document-backend-v1',input_policy='encoder-layout-v2',cutoff=.5,
        primary_window_words=200,comparison_window_words=500,stride_fraction=.5,
        short_policy='whole for poetry/correspondence; unsupported for short prose',
        document_score='maximum mean overlapping-window evidence per canonical word',
        score_is_calibrated_probability=False,copying_flags_adjudicated=False,
        population='development/internal/source-challenge of mixed-human-600-v1.1; no new fitting',
        source_component_grouping=True,selection='first length-eligible response; otherwise first nonempty response',
        models=['encoder-ettin-layout-v2-head-500','encoder-ettin-layout-v2-head-200','gemma-layout-v2-head-500','gemma-layout-v2-head-200'],
        counts=dict(Counter(r['kind'] for r in rows)),split_counts=dict(Counter(r['split'] for r in rows)),
        documents=len(rows),pilot_documents=len(pilot),empty_cases_omitted=missing,
        documents_sha256=file_sha(root/'documents.jsonl'),pilot_sha256=file_sha(root/'pilot.jsonl'),registry_sha256=file_sha(root/'registry.json'),
        permission='User explicitly authorized building the extensible backend and running independent model comparisons; unreviewed copying is diagnostic, not a clean-corpus claim')
    save(root/'protocol.json',protocol)
    public=REPO_ROOT/'data/experiments/document-backend-v1'
    save(public/'protocol.json',protocol)
    save_lines(public/'fixture-index.jsonl',[{k:v for k,v in r.items() if k not in ('text',)} for r in rows])
    return protocol


def overlap(a,b):return max(0,min(a['end'],b['end'])-max(a['start'],b['start']))


def metrics(row,result):
    highlights=result['highlights'];ai=[s for s in row['spans'] if s['origin']=='ai'];human=[s for s in row['spans'] if s['origin']=='human']
    ai_chars=sum(s['end']-s['start'] for s in ai);human_chars=sum(s['end']-s['start'] for s in human)
    tp=sum(overlap(p,t) for p in highlights for t in ai);fp=sum(overlap(p,t) for p in highlights for t in human)
    return dict(ai_characters=ai_chars,human_characters=human_chars,highlighted_ai_characters=tp,
        highlighted_human_characters=fp,ai_character_recall=tp/ai_chars if ai_chars else None,
        human_character_false_highlight_fraction=fp/human_chars if human_chars else None,
        ai_character_precision=tp/(tp+fp) if tp+fp else None)


def slices(rows):
    result=[]
    # Raw denominators are documents, with source components reported separately.
    fields=['kind','split','genre','generator','condition','copying_status','ai_span_band']
    groups=[('overall','all',rows)]
    for field in fields:
        for value in sorted({str(r.get(field)) for r in rows}):groups.append((field,value,[r for r in rows if str(r.get(field))==value]))
    for field,value,items in groups:
        scored=[r for r in items if r['status']=='scored'];human=[r for r in scored if r['kind']=='human'];ai=[r for r in scored if r['kind']!='human']
        positives=sum(r['flagged'] for r in ai);fp=sum(r['flagged'] for r in human)
        counts={name:sum(r[name] for r in items) for name in ['ai_characters','human_characters','highlighted_ai_characters','highlighted_human_characters']}
        result.append(dict(dimension=field,value=value,documents=len(items),source_components=len({r['group'] for r in items}),
            scored=len(scored),unsupported=len(items)-len(scored),human_documents=len(human),human_false_flags=fp,
            human_false_flag_rate=fp/len(human) if human else None,ai_documents=len(ai),ai_detected=positives,
            supported_ai_recall=positives/len(ai) if ai else None,**counts,
            ai_character_recall=counts['highlighted_ai_characters']/counts['ai_characters'] if counts['ai_characters'] else None,
            human_character_false_highlight_fraction=counts['highlighted_human_characters']/counts['human_characters'] if counts['human_characters'] else None))
    return result


def band(words):
    lower=0
    for upper in (25,50,100,200,500):
        if words<upper:return f'{lower}-{upper-1}'
        lower=upper
    return '>=500'


def run(root,phase='pilot',window_lengths=(200,500)):
    window_lengths=tuple(window_lengths)
    if not window_lengths or len(set(window_lengths))!=len(window_lengths) or any(n not in (200,500) for n in window_lengths):
        raise ValueError('Select unique window lengths from 200 and 500')
    protocol=read(root/'protocol.json');input_path=root/('pilot.jsonl' if phase=='pilot' else 'documents.jsonl')
    if file_sha(input_path)!=protocol['pilot_sha256' if phase=='pilot' else 'documents_sha256']:raise ValueError('Fixture input hash mismatch')
    if file_sha(root/'registry.json')!=protocol['registry_sha256']:raise ValueError('Registry changed')
    rows=lines(input_path);output=root/phase;output.mkdir(exist_ok=True)
    registry=Registry.read(root/'registry.json');backend=DetectorBackend(registry,root/'scores.sqlite')
    start=time.monotonic()
    try:
        for model in protocol['models']:
            for length in window_lengths:
                name=f'{model}-window-{length}';target=output/(name+'.jsonl');partial=output/(name+'.partial')
                if target.exists():continue
                completed={};summaries=[]
                if partial.exists():
                    for line in partial.read_text(encoding='utf-8').splitlines():
                        try:record=json.loads(line)
                        except json.JSONDecodeError:break
                        completed[record['id']]=record
                    partial.with_suffix('.resume-backup').write_bytes(partial.read_bytes())
                with partial.open('w',encoding='utf-8') as stream:
                    for i,row in enumerate(rows):
                        if row['id'] in completed:record=completed[row['id']]
                        else:
                            if digest(row['text'])!=row['text_sha256']:raise ValueError('Fixture text hash mismatch')
                            result=backend.analyze(dict(text=row['text'],model_ids=[model],window_words=length,
                                form='verse' if row['genre']=='poetry' else 'prose',
                                short_text_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported'))
                            analysis=result['results'][model]
                            record={k:v for k,v in row.items() if k not in ('text','spans')}
                            record.update(model_id=model,window_words=length,ai_span_band=band(row['ai_words']),
                                status=analysis['status'],flagged=analysis['flagged'],document_score=analysis['document_score'],
                                analysis=result,**metrics(row,analysis))
                        stream.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n');stream.flush()
                        summaries.append({k:v for k,v in record.items() if k!='analysis'})
                        if i%10==0:save(output/'progress.json',dict(state='running',model_id=model,window_words=length,documents=i+1,total=len(rows),elapsed_seconds=time.monotonic()-start))
                partial.replace(target)
                save(output/(name+'-metrics.json'),dict(model=registry.public(model),window_words=length,phase=phase,
                    slices=slices(summaries),diagnostic_only=True,copying_flags_adjudicated=False,elapsed_seconds=time.monotonic()-start))
                print('Completed',phase,model,length,len(rows),flush=True)
        save(output/'progress.json',dict(state='complete',documents=len(rows),cells=len(protocol['models'])*len(window_lengths),window_lengths=list(window_lengths),elapsed_seconds=time.monotonic()-start))
    finally:backend.close()


def parity(root):
    """Use exact old locked inputs to qualify adapters independently of windowing."""
    source=Path('/local/telltale/experiments/encoder-ettin-layout-v2')
    old=lines(source/'locked-test-inputs.jsonl')[:32]
    from prose_detector.models.encoder_input import canonical_text
    registry=Registry.read(root/'registry.json');backend=DetectorBackend(registry,root/'scores.sqlite')
    results=[]
    try:
        for key in read(root/'protocol.json')['models']:
            spec=registry.spec(key);n=spec['train_words']
            folder=source/'locked-tests' if spec['backbone'].startswith('jhu-') else Path('/local/telltale/experiments/gemma-layout-v2/locked-tests')
            expected=lines(folder/f'predictions-{n}-200.jsonl')[:len(old)]
            probabilities,_=backend.predict(key,[canonical_text(r['views']['200']) for r in old])
            scores=[r.get('score',1/(1+math.exp(-max(-700,min(700,r['margin']))))) for r in expected]
            difference=max(abs(a-b) for a,b in zip(probabilities,scores))
            flips=sum((a>=.5)!=(b>=.5) for a,b in zip(probabilities,scores))
            results.append(dict(model_id=key,exact_locked_inputs=len(old),maximum_absolute_difference=difference,decision_flips=flips,passed=flips==0 and difference<.01))
        save(root/'adapter-parity.json',dict(results=results,passed=all(r['passed'] for r in results)))
        if not all(r['passed'] for r in results):raise ValueError('Adapter parity failed; inspect before scoring mixed tests')
    finally:backend.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','parity','pilot','full','sequence']);p.add_argument('--root',type=Path,required=True)
    p.add_argument('--window-words',type=int,nargs='+',choices=(200,500),default=[200,500],help='Selected inference window lengths; retained completed cells are preserved')
    args=p.parse_args()
    if args.action=='prepare':print(json.dumps(prepare(args.root),indent=2))
    elif args.action=='parity':parity(args.root)
    elif args.action=='sequence':
        parity(args.root);run(args.root,'pilot',args.window_words);run(args.root,'full',args.window_words)
    else:run(args.root,args.action,args.window_words)


if __name__=='__main__':main()
