"""Evaluate frozen classifiers without fitting or threshold selection."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from prose_detector.common.storage import ROOT, check
from prose_detector.training.train_contemporary import embeddings, equal_window
from prose_detector.experiments.generalization import RUN, MODELS


def main():
    import joblib
    humans=json.loads((RUN/'frozen-manifest.json').read_text())
    by_id={r['challenge_id']:r for r in humans}
    generated=[json.loads(l) for l in (RUN/'generations.jsonl').read_text().splitlines()]
    keys=[(r['challenge_id'],r['model'],r['condition']) for r in generated]
    assert len(keys)==len(set(keys))==len(humans)*4
    expected={(r['challenge_id'],model,c) for r in humans for model in MODELS for c in (['facts','voice'] if model=='llama3.1:latest' else ['facts'])}
    assert set(keys)==expected
    manifest_hash=hashlib.sha256((RUN/'frozen-manifest.json').read_bytes()).hexdigest()
    assert all(g['manifest_sha256']==manifest_hash for g in generated)
    rows=[{'challenge_id':r['challenge_id'],'publication':r['publication'],'text':r['text'],
           'label':0,'model':'human','condition':'original'} for r in humans]
    for g in generated:
        human=by_id[g['challenge_id']]
        h=human['text'].casefold().split();t=g['text'].casefold().split()
        copies=set(tuple(h[i:i+12]) for i in range(len(h)-11)) & set(tuple(t[i:i+12]) for i in range(len(t)-11))
        rows.append({'challenge_id':g['challenge_id'],'publication':human['publication'],
            'text':g['text'],'label':1,'model':g['model'],'condition':g['condition'],
            'finish':g.get('finish'),'shared_12grams':len(copies)})
    check(50*1024**2)
    scored=[r for r in rows if len(r['text'].split())>=100]
    unscorable=[{k:v for k,v in r.items() if k!='text'}|{'words':len(r['text'].split())} for r in rows if len(r['text'].split())<100]
    texts=[equal_window(r['text']) for r in scored]
    original=ROOT/'experiments/contemporary-v1/trained'
    heads={name:joblib.load(original/f'{name}.joblib') for name in ['tfidf-equal-length','modernbert-equal-length']}
    frozen_hashes={name:hashlib.sha256((original/f'{name}.joblib').read_bytes()).hexdigest() for name in heads}
    features,metadata=embeddings(texts)
    predictions=[]
    for name,model in heads.items():
        probabilities=model.predict_proba(texts if name.startswith('tfidf') else features)[:,1]
        for r,p in zip(scored,probabilities):
            predictions.append({k:v for k,v in r.items() if k!='text'}|{'classifier':name,'score':float(p),'predicted_generated':bool(p>=.5)})
    groups=defaultdict(list)
    for p in predictions: groups[(p['classifier'],p['publication'],p['model'],p['condition'])].append(p)
    breakdown=[]
    for (classifier,publication,model,condition),items in sorted(groups.items()):
        breakdown.append({'classifier':classifier,'publication':publication,'model':model,'condition':condition,
            'n':len(items),'flagged_generated':sum(r['predicted_generated'] for r in items),
            'correct':sum(r['predicted_generated']==bool(r['label']) for r in items)})
    report={'human_documents':len(humans),'generated_outputs':len(generated),'scored_texts':len(scored),
        'unscorable':unscorable,'threshold':.5,'frozen_head_sha256':frozen_hashes,'encoder':metadata,
        'breakdown':breakdown,'limitations':['Tiny sample; one fiction author; same OANC acquisition pipeline',
        'Different generator checkpoints in related Llama families, not modern frontier coverage',
        'No tuning or retraining; no human preference results yet; factual-fidelity review reported separately']}
    for name,value in [('report.json',report),('scored-rows.json',scored),('predictions.json',predictions)]:
        with (RUN/name).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
    exchange=[]
    for r in humans:
        pair={g['condition']:g['text'] for g in generated if g['challenge_id']==r['challenge_id'] and g['model']=='llama3.1:latest'}
        exchange.append({'id':r['challenge_id'],'topic':r['brief']['topic'],'facts':r['brief']['facts'],
                        'constraints':r['brief']['avoid'],'variants':pair})
    (RUN/'blind-review-exchange.json').write_text(json.dumps(exchange,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
