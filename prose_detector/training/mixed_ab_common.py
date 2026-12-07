"""Pure scheduling, selection and metadata metrics for the approved A/B run."""
from collections import Counter,defaultdict,deque
import random


def grouped_order(rows,epoch):
    rng=random.Random(42+epoch);groups=defaultdict(list)
    for i,row in enumerate(rows):groups[row['group']].append(i)
    keys=sorted(groups);rng.shuffle(keys)
    for values in groups.values():rng.shuffle(values)
    queue=deque(keys);result=[]
    while queue:
        group=queue.popleft();result.append(groups[group].pop())
        if groups[group]:queue.append(group)
    assert len(result)==len(rows) and len(set(result))==len(rows)
    return result


def binary_metrics(rows):
    scored=[r for r in rows if r['status']=='scored'];human=[r for r in scored if r['kind']=='human'];ai=[r for r in scored if r['kind']!='human']
    fp=sum(bool(r['flagged']) for r in human);tp=sum(bool(r['flagged']) for r in ai)
    hc=sum(r.get('human_characters',0) for r in rows);hf=sum(r.get('highlighted_human_characters',0) for r in rows)
    ac=sum(r.get('ai_characters',0) for r in rows);at=sum(r.get('highlighted_ai_characters',0) for r in rows)
    return dict(documents=len(rows),scored=len(scored),unsupported=len(rows)-len(scored),groups=len({r['group'] for r in rows}),human_documents=len(human),human_false_flags=fp,human_false_flag_rate=fp/len(human) if human else None,ai_documents=len(ai),ai_detected=tp,ai_recall=tp/len(ai) if ai else None,human_characters=hc,highlighted_human_characters=hf,human_character_false_highlight_fraction=hf/hc if hc else None,ai_characters=ac,highlighted_ai_characters=at,ai_character_recall=at/ac if ac else None,ai_character_precision=at/(at+hf) if at+hf else None)


def facets(rows):
    result=[]
    for fields in [('panel',),('genre',),('generator',),('panel','genre'),('panel','generator'),('panel','generator','genre'),('split',),('copying_status',),('ai_span_band',)]:
        groups=defaultdict(list)
        for row in rows:groups[tuple(str(row.get(f)) for f in fields)].append(row)
        for values,items in sorted(groups.items()):result.append(dict(fields=list(fields),values=list(values),**binary_metrics(items)))
    return result


def development_decision(rows,baseline_human_highlight_fraction,epoch):
    primary=[r for r in rows if r.get('selection_eligible',True)]
    human=binary_metrics([r for r in primary if r['kind']=='human'])
    mixed=binary_metrics([r for r in primary if r['kind']=='mixed'])
    spill=mixed['human_character_false_highlight_fraction'] or 0
    cohorts={};missing={}
    for panel in ('original','conditional_isolated','mixed'):
        genre_rows=defaultdict(list)
        for row in primary:
            if row['panel']==panel and row['kind']!='human' and row['status']=='scored' and row['canonical_words']>=180:genre_rows[row['genre']].append(row)
        recalls={g:binary_metrics(items)['ai_recall'] for g,items in genre_rows.items()}
        cohorts[panel]=sum(recalls.values())/len(recalls) if recalls else 0
        missing[panel]=6-len(recalls)
    score=sum(cohorts.values())/3
    passed=human['human_documents']>0 and human['human_false_flags']==0 and spill<=baseline_human_highlight_fraction+1e-12
    return dict(epoch=epoch,eligible=passed,human=human,mixed=mixed,macro_ai_recall=score,cohort_macro_recall=cohorts,missing_genres=missing,selection_definition='clear-copy-status development only; equal original/conditional/mixed cohort means of represented genre recalls; natural-short inputs excluded from primary recall')


def selection_key(decision):
    if decision['eligible']:return (1,decision['macro_ai_recall'],-decision['mixed']['highlighted_human_characters'],-decision['epoch'])
    return (0,-decision['human']['human_false_flags'],-(decision['mixed']['human_character_false_highlight_fraction'] or 0),decision['macro_ai_recall'],-decision['epoch'])


def bootstrap(rows,replicates=2000):
    import numpy as np
    groups=defaultdict(lambda:[0,0,0,0])
    for row in rows:
        if row['status']!='scored':continue
        vector=groups[row['group']];human=row['kind']=='human'
        vector[0 if human else 2]+=1;vector[1 if human else 3]+=bool(row['flagged'])
    if not groups:return dict(groups=0,replicates=replicates)
    matrix=np.asarray(list(groups.values()),dtype=float);k=len(matrix);rng=np.random.default_rng(42)
    draws=rng.multinomial(k,np.full(k,1/k),size=replicates)@matrix;result=dict(groups=k,replicates=replicates,method='source/brief group bootstrap; repeated windows/documents remain in group')
    for name,total,positive in [('human_false_flag_rate',0,1),('ai_recall',2,3)]:
        valid=draws[:,total]>0
        result[name+'_95_interval']=np.percentile(draws[valid,positive]/draws[valid,total],[2.5,97.5]).tolist() if valid.any() else None
    human_groups=sum(v[0]>0 for v in groups.values())
    if human_groups and sum(v[1] for v in groups.values())==0:
        result['zero_human_flags_group_upper95']=1-.05**(1/human_groups)
        result['zero_event_note']='Bootstrap interval is degenerate at zero observed events; the one-sided upper bound concerns independent source groups with any human flag, not document-level population FPR.'
    return result
