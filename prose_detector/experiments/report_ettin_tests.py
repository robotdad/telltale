"""Aggregate frozen Ettin test predictions without selecting new cutoffs."""
from collections import defaultdict
import json
import hashlib
import numpy as np
from scipy.special import expit
from sklearn.metrics import roc_auc_score
from prose_detector.common.paths import REPO_ROOT


ROOT=REPO_ROOT/'data/experiments/encoder-ettin-layout-v2'


def metrics(rows,threshold):
    y=np.array([r['label'] for r in rows])
    scores=np.array([r['value'] for r in rows])
    h=y==0
    g=y==1
    fp=int(sum(scores[h]>=threshold))
    tp=int(sum(scores[g]>=threshold))
    return dict(humans=int(sum(h)),generated=int(sum(g)),false_positives=fp,true_positives=tp,
                human_fpr=fp/sum(h) if sum(h) else None,recall=tp/sum(g) if sum(g) else None,
                balanced_accuracy=((1-fp/sum(h))+tp/sum(g))/2 if sum(h) and sum(g) else None,
                auroc=float(roc_auc_score(y,scores)) if sum(h) and sum(g) else None)


def intervals(rows,threshold):
    rng=np.random.default_rng(42)
    rates=[]
    for label in (0,1):
        groups=defaultdict(list)
        for r in rows:
            if r['label']==label:
                groups[r['group']].append(r['value']>=threshold)
        groups=np.array([[sum(v),len(v)] for v in groups.values()])
        draws=rng.integers(len(groups),size=(2000,len(groups)))
        totals=groups[draws].sum(axis=1)
        rates.append(totals[:,0]/totals[:,1])
    return dict(human_fpr=np.quantile(rates[0],[.025,.975]).tolist(),
                recall=np.quantile(rates[1],[.025,.975]).tolist(),
                balanced_accuracy=np.quantile((1-rates[0]+rates[1])/2,[.025,.975]).tolist())


def main():
    folder=ROOT/'locked-tests'
    receipt=json.loads((folder/'receipt.json').read_text())
    if not receipt['complete']:
        raise ValueError('Tests incomplete')
    spec=json.loads((folder/'config.json').read_text())
    calibrators=ROOT/'calibration/calibrators.json'
    if (hashlib.sha256(calibrators.read_bytes()).hexdigest()!=spec['calibrators_sha256']
            or receipt['inputs_sha256']!=spec['inputs_sha256']):
        raise ValueError('Locked calibration or inputs changed')
    cal={r['length']:r for r in json.loads(calibrators.read_text())['results']}
    results=[]
    errors=[]
    for train in (200,500,1000):
        for test in (200,500,1000):
            raw=[json.loads(s) for s in (folder/f'predictions-{train}-{test}.jsonl').read_text().splitlines()]
            if len(raw)!=2786 or len({r['unit'] for r in raw})!=2786:
                raise ValueError('Wrong test ledger')
            for split in ('internal_test','challenge'):
                subset=[r for r in raw if (r['split']=='internal_test')==(split=='internal_test')]
                for operating in ('calibrated','raw_0.5'):
                    rows=[dict(r,value=float(expit(cal[train]['coefficient']*r['margin']+cal[train]['intercept']))
                               if operating=='calibrated' else r['margin']) for r in subset]
                    threshold=cal[train]['threshold'] if operating=='calibrated' else 0
                    slices={}
                    for field in ('genre','source','condition'):
                        groups=defaultdict(list)
                        for r in rows:groups[r[field]].append(r)
                        slices[field]={k:metrics(v,threshold) for k,v in groups.items()}
                    results.append(dict(train_length=train,test_length=test,split=split,operating_point=operating,
                            threshold=threshold,**metrics(rows,threshold),grouped_95_intervals=intervals(rows,threshold),
                            slices=slices))
                    for r in rows:
                        if int(r['value']>=threshold)!=r['label']:
                            errors.append({k:v for k,v in r.items() if k!='value'}|
                                          dict(operating_point=operating,score=r['value'],threshold=threshold))
    (folder/'metrics.json').write_text(json.dumps(results,indent=2)+'\n')
    (folder/'errors.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in errors))
    out=['# Locked Ettin internal and challenge tests','',
         'All three retained training checkpoints were scored at all three prose lengths. Whole poems and letters stay whole in each cell. The checkpoint and cutoff for a training length were fixed before testing and reused across test lengths.','',
         'Internal contains 150 human and 1,197 generated units. Challenge contains 150 reserved-source human and 1,289 reserved-brief generated units. These are different types of challenge.','']
    for op in ('calibrated','raw_0.5'):
        out+=['## '+op,'','Cells give human false positives / 150, followed by generated detection percentage.','',
              '| Train words | Test words | Internal | Challenge |','| ---: | ---: | ---: | ---: |']
        for train in (200,500,1000):
            for test in (200,500,1000):
                cells=[next(r for r in results if r['train_length']==train and r['test_length']==test and r['operating_point']==op and r['split']==s)
                       for s in ('internal_test','challenge')]
                out.append(f"| {train} | {test} | "+' | '.join(f"{r['false_positives']}/150 · {100*r['recall']:.2f}%" for r in cells)+' |')
    out+=['','## Matched-length genre results','',
          '| Operating point | Split | Length | Genre | Human flags / humans | AI detected / generated |','| --- | --- | ---: | --- | ---: | ---: |']
    for r in results:
        if r['train_length']!=r['test_length']:continue
        for genre,m in r['slices']['genre'].items():
            out.append(f"| {r['operating_point']} | {r['split']} | {r['train_length']} | {genre} | {m['false_positives']}/{m['humans']} | {m['true_positives']}/{m['generated']} |")
    out+=['','The [full metrics](metrics.json) include AUROC, grouped percentile intervals, genre, source, generator and generation-condition breakdowns. [Error IDs](errors.jsonl) retain both operating points. Bootstrap intervals resample human leakage components and generated topic groups separately. Zero observed errors can produce a zero-width bootstrap interval and do not establish zero population risk. Provider-held-out fits remain a separate training experiment.','']
    (folder/'REPORT.md').write_text('\n'.join(out),encoding='utf-8')


if __name__=='__main__':
    main()
