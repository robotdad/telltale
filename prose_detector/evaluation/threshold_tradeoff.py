"""Select A/B cutoffs on saved development humans; replay diagnostic scores only."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
import math
from pathlib import Path

from prose_detector.common.paths import REPO_ROOT
from prose_detector.training.mixed_ab_common import bootstrap


def read_lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,obj):p.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def jl(p,rows):p.write_text(''.join(json.dumps(r,allow_nan=False)+'\n' for r in rows),encoding='utf-8')


def cutoff(humans,target):
    scores=sorted([r['document_score'] for r in humans if r['status']=='scored'],reverse=True)
    if not scores or not 0<=target<1:raise ValueError('Need scored humans and an FPR target in [0,1)')
    if any(not math.isfinite(s) or not 0<=s<=1 for s in scores):raise ValueError('Invalid saved score')
    budget=math.floor(target*len(scores));boundary=scores[budget]
    threshold=math.nextafter(boundary,math.inf)
    count=sum(s>=threshold for s in scores)
    assert count<=budget
    return dict(cutoff=threshold,strict_boundary=boundary,rule='score >= cutoff; equivalently score > strict_boundary',target=target,human_budget=budget,development_humans=len(scores),development_false_flags=count,development_false_flag_rate=count/len(scores),ties_kept_together=True,all_flags_disabled=threshold>1)


def metrics(rows,threshold):
    scored=[r for r in rows if r['status']=='scored'];human=[r for r in scored if r['kind']=='human'];ai=[r for r in scored if r['kind']!='human']
    fp=sum(r['document_score']>=threshold for r in human);tp=sum(r['document_score']>=threshold for r in ai)
    return dict(documents=len(rows),supported=len(scored),unsupported=len(rows)-len(scored),source_groups=len({r['group'] for r in rows}),human_documents=len(human),human_false_flags=fp,human_false_flag_rate=fp/len(human) if human else None,ai_documents=len(ai),ai_detected=tp,ai_detection_rate=tp/len(ai) if ai else None)


def facets(rows,threshold):
    result=[]
    for fields in [('panel',),('panel','generator'),('panel','genre'),('panel','generator','genre'),('genre',),('copying_status',),('split',)]:
        groups=defaultdict(list)
        for r in rows:groups[tuple(str(r.get(f)) for f in fields)].append(r)
        for values,rs in sorted(groups.items()):result.append(dict(fields=list(fields),values=list(values),**metrics(rs,threshold)))
    return result


def auc(human,ai):
    values=sorted([(r['document_score'],0) for r in human if r['status']=='scored']+[(r['document_score'],1) for r in ai if r['status']=='scored'])
    positive=sum(label for _,label in values);negative=len(values)-positive
    if not positive or not negative:return None
    rank_sum=0.;start=0
    while start<len(values):
        end=start+1
        while end<len(values) and values[end][0]==values[start][0]:end+=1
        rank_sum+=sum(label for _,label in values[start:end])*(start+1+end)/2;start=end
    return (rank_sum-positive*(positive+1)/2)/(positive*negative)


def analyze(run_name):
    out=REPO_ROOT/'data/experiments'/run_name
    if out.exists():raise FileExistsError('Preserve the prior threshold study; choose a new --run ID')
    out.mkdir(parents=True)
    source=REPO_ROOT/'data/experiments/ettin-mixed-v3-ab';results={};hashes={};flags=[];recommended_errors=[]
    for arm,epoch in [('A',1),('B',2)]:
        selected=json.loads((source/arm/'selected.json').read_text(encoding='utf-8'))
        if selected['epoch']!=epoch:raise ValueError('Do not reselect epochs in the cutoff study')
        dev_path=source/'results'/f'development-{arm}-epoch-{epoch}-predictions.jsonl';test_path=source/'results'/f'diagnostic-{arm}-predictions.jsonl'
        dev=read_lines(dev_path);test=read_lines(test_path);model=selected['model']['id']
        assert len({r['id'] for r in test})==len(test)
        if {r['id'] for r in dev}&{r['id'] for r in test}:raise ValueError('Development and diagnostic IDs overlap')
        if {r['group'] for r in dev}&{r['group'] for r in test}:raise ValueError('Development and diagnostic source groups overlap')
        if any(r['model_id']!=model for r in dev+test):raise ValueError('Checkpoint identity differs')
        hashes.update({str(p.relative_to(REPO_ROOT)):sha(p) for p in [dev_path,test_path,source/arm/'selected.json']})
        humans=[r for r in dev if r['kind']=='human'];points={}
        for name,target in [('dev_zero',0),('dev_half_percent',.005),('dev_one_percent',.01)]:
            points[name]=cutoff(humans,target)
        points['raw_half']=dict(cutoff=.5,selection='original reference; not matched FPR')
        for point in points.values():
            threshold=point['cutoff'];point['development']=metrics(dev,threshold);point['diagnostic']=metrics(test,threshold);point['facets']=facets(test,threshold)
            point['clear_diagnostic']=metrics([r for r in test if r.get('selection_eligible',True)],threshold)
            point['clear_facets']=facets([r for r in test if r.get('selection_eligible',True)],threshold)
        recommended=points['dev_zero']['cutoff']
        for r in test:
            decisions={name:r['document_score']>=p['cutoff'] if r['status']=='scored' else None for name,p in points.items()}
            flags.append(dict(id=r['id'],model_id=model,status=r['status'],score=r['document_score'],flagged_by_point=decisions))
            wrong=r['status']!='scored' or (r['kind']=='human' and decisions['dev_zero']) or (r['kind']!='human' and not decisions['dev_zero'])
            if wrong:recommended_errors.append({k:r[k] for k in ['id','group','parent_unit_id','kind','panel','genre','split','generator','copying_status','selection_eligible','status','document_score'] if k in r}|dict(model_id=model,cutoff=recommended,flagged=decisions['dev_zero']))
        intervals={};ranking={}
        for panel in ('original','conditional_isolated','mixed'):
            h=[r for r in test if r['kind']=='human' and (r['panel']=='original' if panel=='original' else r['panel']=='human_control')]
            a=[r for r in test if r['panel']==panel and r['kind']!='human']
            ranking[panel]=auc(h,a)
            intervals[panel]=bootstrap([r|dict(flagged=r['document_score']>=recommended if r['status']=='scored' else None) for r in h+a])
        human_errors=[r for r in test if r['kind']=='human' and r['status']=='scored' and r['document_score']>=recommended]
        results[arm]=dict(model_id=model,points=points,auroc=ranking,recommended_point='dev_zero',recommended_cutoff=recommended,recommended_intervals=intervals,human_error_ids=[r['id'] for r in human_errors],human_error_parent_units=len({r['parent_unit_id'] for r in human_errors}),human_error_groups=len({r['group'] for r in human_errors}))
    hashes[str(Path(__file__).relative_to(REPO_ROOT))]=sha(Path(__file__))
    save(out/'comparison.json',dict(run=run_name,method='Post-hoc exploratory cutoff study; checkpoint epochs fixed; cutoff selection uses development human scores only; diagnostics are previously opened and never used to choose cutoffs',targets=[0,.005,.01],unsupported_counted_as_negative=False,score_precision='Stored float scores; exact nextafter cutoffs preserve ties. Never round B cutoff to 1.0.',highlights_recomputed=False,highlight_limitation='Saved aggregate document scores support document decisions only; existing 0.5 character highlights are not reused as if they were recalculated.',calibration_set_used=False,inference_calls=0,training_runs=0,source_hashes=hashes,arms=results))
    jl(out/'replayed-flags.jsonl',flags);jl(out/'recommended-errors.jsonl',recommended_errors)
    write_report(out,results)
    print(json.dumps({arm:dict(model_id=r['model_id'],cutoff=r['recommended_cutoff'],points={name:p['diagnostic'] for name,p in r['points'].items()},auroc=r['auroc']) for arm,r in results.items()},indent=2))


def write_report(out,arms):
    def percent(x):return f'{100*x:.1f}%' if x is not None else 'n/a'
    def find(arm,fields,values,clear=False):
        point=arms[arm]['points']['dev_zero'];return next(r for r in point['clear_facets' if clear else 'facets'] if r['fields']==fields and r['values']==values)
    text=['# A/B detection at low human false-flag operating points','',
        'Recorded 6 December 2026. Saved-score analysis only: no training, new inference, API calls, calibration-set use or live-backend cutoff changes. Checkpoints remain fixed at the previously selected diagnostic epochs. Localization C has not started.', '',
        '## Selection rule','',
        'Choose the lowest cutoff satisfying each development-human error budget, keeping tied scores together. There are 278 supported development human documents (280 submitted, two unsupported), from grouped/repeated controls. Budgets are 0, 1 and 2 flags for target caps of 0%, 0.5% and 1%. One supported document is 0.36 percentage points, so these data cannot establish a population rate like 1 in 10,000. All diagnostic results below are on previously opened internal/source-challenge data and remain exploratory.', '',
        '| Arm and exact checkpoint | Development target cap | Cutoff (full precision) | Dev human flags | Diagnostic human flags | Original AI detection | Isolated conditional detection | Mixed detection |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for arm,r in arms.items():
        for point_name in ('dev_zero','dev_half_percent','dev_one_percent','raw_half'):
            point=r['points'][point_name];h=point['diagnostic'];dev=point['development'];facets_=point['facets']
            panels={f['values'][0]:f for f in facets_ if f['fields']==['panel']}
            target=percent(point['target']) if 'target' in point else 'raw 0.5 reference'
            text.append(f'| {arm}: {r["model_id"]} | {target} | {point["cutoff"]!r} | {dev["human_false_flags"]}/{dev["human_documents"]} | {h["human_false_flags"]}/{h["human_documents"]} ({percent(h["human_false_flag_rate"])}) | {percent(panels["original"]["ai_detection_rate"])} | {percent(panels["conditional_isolated"]["ai_detection_rate"])} | {percent(panels["mixed"]["ai_detection_rate"])} |')
    text+=['', 'Equal development targets do not guarantee equal diagnostic false-positive rates. For the recommended zero-development-flag point, both happen to give 3/834 diagnostic human flags (0.36%). At relaxed caps, observed diagnostic rates differ; do not label them matched diagnostic rates. A cannot realize two development flags at the next cutoff because three scores are tied, so its 0.5% and 1% target caps select the same point.', '',
        '## Recommended experimental cutoffs','',f'- A: {arms["A"]["recommended_cutoff"]!r}. B: {arms["B"]["recommended_cutoff"]!r}. These are development-selected zero-observed-flag candidates, not validated population guarantees or calibrated authorship probabilities.',
        '- Preserve the exact machine-readable numbers. B being close to 1 does not mean 99.999% authorship certainty. This reflects the classifier score scale. No global/API default is changed.',
        '- B retains a substantial conditional/mixed advantage at the same observed diagnostic human error count, but loses original-work AI sensitivity at this conservative point. There is no single winning checkpoint across every task.', '',
        '## By generator at the recommended points','', '| Exact generator ID | Original AI A -> B | Isolated conditional A -> B | Mixed A -> B |','| --- | ---: | ---: | ---: |']
    models=sorted({f['values'][1] for f in arms['A']['points']['dev_zero']['facets'] if f['fields']==['panel','generator'] and f['values'][0]=='mixed'})
    for model in models:
        cells=[]
        for panel in ('original','conditional_isolated','mixed'):
            cells.append(' -> '.join(percent(find(a,['panel','generator'],[panel,model])['ai_detection_rate']) for a in ('A','B')))
        text.append('| '+model+' | '+' | '.join(cells)+' |')
    text+=['','## By genre at the recommended points','', '| Genre | Human flags A -> B (same denominator) | Original AI A -> B | Isolated conditional A -> B | Mixed A -> B |','| --- | ---: | ---: | ---: | ---: |']
    genres=['fiction','essays_reviews_memoir_personal_narrative','journalism_reportage','expository','poetry','correspondence']
    for genre in genres:
        h=[find(a,['genre'],[genre]) for a in ('A','B')];cells=[f'{h[0]["human_false_flags"]}/{h[0]["human_documents"]} -> {h[1]["human_false_flags"]}/{h[1]["human_documents"]}']
        for panel in ('original','conditional_isolated','mixed'):cells.append(' -> '.join(percent(find(a,['panel','genre'],[panel,genre])['ai_detection_rate']) for a in ('A','B')))
        text.append('| '+genre+' | '+' | '.join(cells)+' |')
    text+=['','## Joint model/genre mixed detection','', '| Generator | Fiction | Essays/memoir | Journalism | Expository | Poetry | Correspondence |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for model in models:
        cells=[' -> '.join(percent(find(a,['panel','generator','genre'],['mixed',model,genre])['ai_detection_rate']) for a in ('A','B')) for genre in genres]
        text.append('| '+model+' | '+' | '.join(cells)+' |')
    text+=['','## Interpretation and boundaries','',
        'B is conditional-AI passage adaptation, not actual mixed-window/token-supervised training. C would test direct human/AI provenance supervision and boundary localization. This comparison supports proceeding to that experiment: B carries more useful conditional signal at an equally low observed human error rate. C remains unstarted pending an explicit instruction. Before fitting C, amend its evaluation rule to development-selected matched human-error budgets instead of requiring every newly trained head to work at raw 0.5; freeze its own cutoffs before diagnostic scoring. Retain A/B references and original pure examples in replay, and measure original-work recall as well as conditional/mixed gains.', '',
        'Document-score replay cannot recompute word/character highlights or the earlier mixed-human-character spill gate. No claim that C\'s earlier localization gate now passes is made. That gate concerns localization evidence and requires a corresponding token/window-score evaluation; the new cutoff recommendation concerns document presence only.', '',
        'The full JSON retains unambiguous-copy-status subsets, all copying-status/genre/model/split facets, threshold-independent AUROC, source-group bootstrap intervals, exact cutoffs/hashes and zero-event limitations. recommended-errors.jsonl records human false flags and missed/unsupported AI IDs at the recommended points. replayed-flags.jsonl records every diagnostic decision without source text. Original diagnostics remain immutable.', '',
        'Reproduce: `python -m prose_detector evaluation compare-cutoffs --run NEW-RUN-ID`. Existing analysis directories are never overwritten.', '']
    (out/'REPORT.md').write_text('\n'.join(text),encoding='utf-8')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',default='ettin-mixed-v3-thresholds-v1');args=p.parse_args()
    if Path(args.run).name!=args.run:raise ValueError('Expected a run directory name')
    analyze(args.run)


if __name__=='__main__':main()
