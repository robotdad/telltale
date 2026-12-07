"""Calibrate once on calibration rows, then score untouched evaluation partitions."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
import random
from pathlib import Path
from prose_detector.training.train_study import ModelArm, load_manifest, file_sha, input_policy, policy_from_receipt

def interval(k,n):
    if not n:
        return None
    z=1.95996398454; p=k/n; d=1+z*z/n
    center=(p+z*z/(2*n))/d
    delta=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0,center-delta),min(1,center+delta)]

def threshold_for_humans(scores, target=.01):
    if not scores:
        raise ValueError('No calibration humans')
    # Strictly exceed the boundary score to handle ties conservatively.
    descending=sorted(scores,reverse=True)
    allowed=math.floor(target*len(descending))
    return math.nextafter(descending[allowed],math.inf)

def metrics(rows,threshold):
    humans=[r for r in rows if r['label']==0]
    machines=[r for r in rows if r['label']==1]
    fp=sum(r['machine_score']>=threshold for r in humans)
    tp=sum(r['machine_score']>=threshold for r in machines)
    return {'human_count':len(humans),'human_false_positives':fp,
        'human_fpr':fp/len(humans) if humans else None,'human_fpr_wilson95':interval(fp,len(humans)),
        'generated_count':len(machines),'generated_detected':tp,
        'generated_detection':tp/len(machines) if machines else None,
        'generated_detection_wilson95':interval(tp,len(machines)),
        'interval_note':'Wilson intervals treat passages as independent; use author-group bootstrap where available',
        'human_fpr_cluster_bootstrap95':cluster_interval(humans,threshold),
        'generated_detection_cluster_bootstrap95':cluster_interval(machines,threshold)}

def cluster_interval(rows,threshold):
    groups=defaultdict(list)
    for row in rows:
        if not row.get('evaluation_cluster'):return None
        groups[row['evaluation_cluster']].append(row)
    if len(groups)<2:return None
    totals=[(sum(r['machine_score']>=threshold for r in rs),len(rs)) for rs in groups.values()]
    rng=random.Random(731);samples=[]
    for _ in range(500):
        sampled=rng.choices(totals,k=len(totals))
        samples.append(sum(x[0] for x in sampled)/sum(x[1] for x in sampled))
    samples.sort()
    return {'interval':[samples[12],samples[487]],'clusters':len(groups),'resamples':500,'unit':'author/work connected component; generated texts inherit human-parent cluster'}

def main(args):
    import torch
    manifest,rows=load_manifest(args.manifest)
    if args.zero_shot:
        args.run.mkdir(parents=True,exist_ok=False)
        training={'arm':'decision','complete':True,'manifest_sha256':hashlib.sha256(args.manifest.read_bytes()).hexdigest(),'adaptation':'none; native zero-shot classification',
            'input_policy':input_policy(args.window_words or None,args.max_tokens)}
    else:training=json.loads((args.run/'training-receipt.json').read_text())
    assert training['complete']
    assert training['manifest_sha256']==hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    if not args.zero_shot:
        for name,digest in training['checkpoint_files'].items():assert file_sha(args.run/'checkpoint'/name)==digest
    out=args.run/'evaluation'
    out.mkdir(exist_ok=False)
    policy=policy_from_receipt(training)
    arm=ModelArm(training['arm'],policy['window_words'],policy['max_tokens'])
    if not args.zero_shot:arm.restore(args.run/'checkpoint')
    arm.model.eval()
    if not args.zero_shot:
        from prose_detector.training.train_study import verify_restored_scores
        (out/'checkpoint-roundtrip.json').write_text(json.dumps(verify_restored_scores(arm,rows,training),indent=2))
    def score(partition):
        selected=[r for r in rows if r['split']==partition]
        results=[]
        with torch.inference_mode():
            for start in range(0,len(selected),args.batch_size):
                batch=selected[start:start+args.batch_size]
                with torch.autocast('cuda',dtype=torch.bfloat16):
                    probabilities=arm.score(batch)
                    reversed_probabilities=arm.score(batch,flip_labels=True) if arm.name=='decision' else probabilities
                if any(not math.isfinite(float(v)) or not 0<=v<=1 for v in probabilities+reversed_probabilities):
                    raise ValueError('Nonfinite or invalid probability from classifier')
                for row,value,reverse in zip(batch,probabilities,reversed_probabilities):
                    results.append({'id':row['id'],'parent_id':row.get('parent_id'),'label':row['label'],
                        'split':partition,'source':row['source'],'genre':row['genre'],
                        'generator_family':row.get('generator_family'),'machine_score':value,
                        'evaluation_cluster':row.get('evaluation_cluster'),
                        'reversed_label_order_score':reverse})
                if start % 100 == 0:
                    print(json.dumps({'arm':training['arm'],'partition':partition,'scored':len(results),'total':len(selected)}),flush=True)
        (out/(partition+'-predictions.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in results))
        return results
    calibration=score('calibration')
    threshold=threshold_for_humans([r['machine_score'] for r in calibration if r['label']==0])
    calibration_receipt={'threshold':threshold,'target_empirical_human_fpr':.01,
        'method':'Human calibration score order statistic; ties handled conservatively',
        'calibration_metrics':metrics(calibration,threshold),
        'warning':'Empirical calibration target is not a population false-positive guarantee'}
    (out/'frozen-threshold.json').write_text(json.dumps(calibration_receipt,indent=2))
    report={'calibration':calibration_receipt,'partitions':{},'adaptation':training.get('adaptation','supervised'),
        'input_policy':arm.input_policy,'effective_token_limit':arm.token_limit}
    for partition in ['development','test','source_holdout']:
        scored=score(partition)
        groups=defaultdict(list)
        for row in scored:
            for field in ['source','genre','generator_family']:
                groups[field+':'+str(row[field])].append(row)
        report['partitions'][partition]={'overall':metrics(scored,threshold),
            'slices':{key:metrics(value,threshold) for key,value in groups.items()},
            'label_order_max_absolute_delta':max((abs(r['machine_score']-r['reversed_label_order_score']) for r in scored),default=None)}
    (out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({'arm':training['arm'],'adaptation':report['adaptation'],'threshold':threshold,
        'partitions':{key:value['overall'] for key,value in report['partitions'].items()}},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--run',type=Path,required=True);p.add_argument('--batch-size',type=int,default=4)
    p.add_argument('--zero-shot',action='store_true')
    p.add_argument('--window-words',type=int,default=0,help='Zero-shot only; trained runs restore their saved input policy')
    p.add_argument('--max-tokens',type=int,default=4096,help='Zero-shot only; overflow raises an error')
    main(p.parse_args())
