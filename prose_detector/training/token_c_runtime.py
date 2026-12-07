"""Approved mixed-token C fit, with development-only operating points and selection."""
import argparse
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import random
import shutil
import time

from prose_detector.backend.registry import Registry,file_sha
from prose_detector.backend.service import DetectorBackend
from prose_detector.backend.scanner import document,windows,digest
from prose_detector.backend.benchmark import metrics,band
from prose_detector.backend.token_adapter import create_model,predict_words,TokenEttinAdapter
from prose_detector.evaluation.threshold_tradeoff import cutoff
from prose_detector.training.mixed_ab_common import grouped_order,facets,bootstrap
from prose_detector.training.token_c_common import row_token_weights,boundary_metrics,localization_metrics,epoch_decision,decision_key
from prose_detector.training.ettin_mixed_runtime import read,lines,save,jl


class LiveTokenAdapter:
    active=None
    def __init__(self,spec):
        if self.active is None:raise RuntimeError('Live token adapter requires the active trainer')
        self.model,self.tokenizer=self.active
    def predict_words(self,texts):return predict_words(self.model,self.tokenizer,texts)
    def close(self):pass


class LiveRegistry(Registry):
    def create(self,key):return LiveTokenAdapter(self.spec(key))


def prefill(backend,key,rows):
    unique={}
    for row in rows:
        for w in windows(document(row['text']),200,form='verse' if row['genre']=='poetry' else 'prose',short_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported'):unique.setdefault(w['window_id'],w['text'])
    if backend.registry.spec(key).get('output_type')=='token_evidence':backend.predict_words(key,list(unique.values()))
    else:backend.predict(key,list(unique.values()))


def evaluate(root,backend,key,rows,name,intervals=False):
    records=[]
    for i,row in enumerate(rows):
        result=backend.analyze(dict(text=row['text'],model_ids=[key],window_words=200,form='verse' if row['genre']=='poetry' else 'prose',short_text_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported'))['results'][key]
        b=boundary_metrics(row,result['highlights'],document(row['text']))
        records.append({k:v for k,v in row.items() if k not in ('text','spans')}|dict(model_id=key,cutoff=result['threshold'],canonical_words=result['canonical_words'],window_words=200,status=result['status'],document_score=result['document_score'],flagged=result['flagged'],ai_span_band=band(row['ai_words']),highlights=result['highlights'],**metrics(row,result),**b))
        if i%500==0:save(root/'state.json',dict(state='running',stage='evaluation',point=name,documents=i+1,total=len(rows),at_unix=time.time()))
    jl(root/'results'/f'{name}-predictions.jsonl',records)
    errors=[r for r in records if r['status']!='scored' or (r['kind']=='human' and r['flagged']) or (r['kind']!='human' and not r['flagged']) or r['highlighted_human_characters']>0]
    jl(root/'results'/f'{name}-errors.jsonl',errors)
    primary=[r for r in records if r['genre']!='poetry' and r.get('selection_eligible',True)]
    report=dict(model_id=key,point=name,cutoff=backend.registry.spec(key).get('cutoff',.5),overall=localization_metrics(records),primary_nonpoetry_clear=localization_metrics(primary),poetry=localization_metrics([r for r in records if r['genre']=='poetry']),facets=facets(records),localization_by_genre={g:localization_metrics([r for r in records if r['genre']==g and r['kind']=='mixed']) for g in sorted({r['genre'] for r in records})},primary_human=localization_metrics([r for r in primary if r['kind']=='human']),primary_mixed=localization_metrics([r for r in primary if r['kind']=='mixed']),diagnostic_only=name.startswith('diagnostic'))
    if intervals:report['grouped_intervals']={p:bootstrap([r for r in records if r['panel']==p]) for p in sorted({r['panel'] for r in records})}
    save(root/'results'/f'{name}-metrics.json',report)
    return records,report


def baseline(root,config,dev):
    old=Path(config['ab_root']);selected=read(old/'B/selected.json');spec=dict(selected['model']);saved=lines(old/'results/development-B-epoch-2-predictions.jsonl')
    point=cutoff([r for r in saved if r['kind']=='human' and r['genre']!='poetry'],0)
    spec['cutoff']=point['cutoff'];backend=DetectorBackend(Registry(dict(schema_version=1,models=[spec])),root/'baseline-scores.sqlite')
    try:
        prefill(backend,spec['id'],dev);_,report=evaluate(root,backend,spec['id'],dev,'baseline-B-prose-zero')
    finally:backend.close()
    spill=report['primary_mixed']['human_character_false_highlight_fraction'] or 0
    save(root/'baseline.json',dict(model_id=spec['id'],cutoff=point['cutoff'],primary_mixed_human_character_spill=spill,cutoff_selection=point,primary_human=report['primary_human'],primary_mixed=report['primary_mixed']))
    return spill


def execute(root):
    import numpy as np
    import torch
    from transformers import AutoTokenizer
    os.umask(0o077);config=read(root/'run-config.json')
    if not config['execution_authorized'] or config['authorized_arm']!='C':raise ValueError('C launch authorization missing')
    for name,digest_ in read(root/'bundle-manifest.json').items():
        if file_sha(root/name)!=digest_:raise ValueError('C bundle changed: '+name)
    if read(Path(config['ab_root'])/'state.json')['state']!='complete':raise RuntimeError('A/B must be complete')
    if file_sha(config['initial_checkpoint'])!=config['initial_checkpoint_sha256']:raise ValueError('B initialization checkpoint changed')
    if shutil.disk_usage(root).free<200*1024**3:raise RuntimeError('Free disk reserve below 200 GiB')
    save(root/'state.json',dict(state='running',stage='token_preflight',at_unix=time.time()))
    torch.set_num_threads(8);random.seed(42);np.random.seed(42);torch.manual_seed(42);torch.cuda.manual_seed_all(42)
    tokenizer=AutoTokenizer.from_pretrained(config['backbone'],revision=config['revision'],cache_dir=config['cache_dir'],local_files_only=True)
    rows=lines(root/'train-C.jsonl')
    if len(rows)!=16144 or len({r['id'] for r in rows})!=len(rows):raise ValueError('C population changed')
    total_active=0;mass=defaultdict(float)
    for row in rows:
        if row['split']!='train' or row.get('exclusion_reasons'):raise ValueError('Excluded/nontraining row entered C')
        if digest(row['text'])!=row['text_sha256'] or tokenizer(row['text'],truncation=False)['input_ids']!=row['token_ids']:raise ValueError('Runtime tokenizer/preflight mismatch')
        if len(row['token_ids'])!=len(row['token_labels']) or len(row['token_ids'])>7999 or not set(row['token_labels'])<={-100,0,1}:raise ValueError('Invalid provenance labels')
        for label,weight in zip(row['token_labels'],row_token_weights(row)):
            if label!=-100:total_active+=1;mass[row['pool'],label]+=weight
    if any(abs(value/total_active-.25)>1e-8 for value in mass.values()) or len(mass)!=4:raise ValueError('C loss mass is not balanced')
    save(root/'token-preflight.json',dict(passed=True,training_windows=len(rows),mixed_windows=sum(r['pool']=='mixed' for r in rows),pure_windows=sum(r['pool']=='pure' for r in rows),nonignored_tokens=total_active,loss_mass={str(k):v for k,v in mass.items()},runtime_tokenizer_matches_preflight=True,max_tokens=max(r['tokens'] for r in rows)))
    evaluation=lines(root/'original-evaluation.jsonl')+lines(root/'mixed-evaluation.jsonl');dev=[r for r in evaluation if r['split']=='development'];held=[r for r in evaluation if r['split']!='development']
    baseline_spill=baseline(root,config,dev)
    model=create_model(config,from_passage=True).cuda();optimizer=torch.optim.AdamW([dict(params=model.encoder.parameters(),lr=1e-5),dict(params=model.token_head.parameters(),lr=2e-5)],weight_decay=.01)
    folder=root/'C';folder.mkdir(exist_ok=True);best=None;decisions=[];average_tokens=total_active/len(rows)
    try:
        for epoch in range(1,4):
            model.train();order=grouped_order(rows,epoch);optimizer.zero_grad(set_to_none=True);started=time.monotonic();tokens=0
            for start in range(0,len(order),32):
                group=order[start:start+32]
                for offset in range(0,len(group),2):
                    selected=[rows[i] for i in group[offset:offset+2]];batch=tokenizer.pad(dict(input_ids=[r['token_ids'] for r in selected]),return_tensors='pt').to('cuda');length=batch['input_ids'].shape[1]
                    labels=torch.tensor([r['token_labels']+[-100]*(length-len(r['token_labels'])) for r in selected],device='cuda');weights=torch.tensor([row_token_weights(r)+[0.]*(length-len(r['token_labels'])) for r in selected],device='cuda')
                    with torch.autocast('cuda',dtype=torch.bfloat16):
                        logits=model(**batch).float();ce=torch.nn.functional.cross_entropy(logits.reshape(-1,2),labels.reshape(-1),ignore_index=-100,reduction='none').reshape(labels.shape)
                        loss=(ce*weights).sum()/(len(group)*average_tokens)
                    if not torch.isfinite(loss):raise ValueError('Nonfinite C loss')
                    loss.backward();tokens+=sum(r['tokens'] for r in selected)
                torch.nn.utils.clip_grad_norm_(model.parameters(),1);optimizer.step();optimizer.zero_grad(set_to_none=True)
                if start%320==0:save(root/'state.json',dict(state='running',stage='training_C',epoch=epoch,examples=start+len(group),total=len(rows),tokens_per_second=tokens/max(.001,time.monotonic()-started),at_unix=time.time()))
            seconds=time.monotonic()-started;temporary=folder/f'epoch-{epoch}.pt.tmp';torch.save(model.state_dict(),temporary);temporary.replace(folder/f'epoch-{epoch}.pt')
            temporary=folder/'resume-latest.pt.tmp';torch.save(dict(epoch=epoch,optimizer=optimizer.state_dict(),python_rng=random.getstate(),numpy_rng=np.random.get_state(),torch_rng=torch.get_rng_state(),cuda_rng=torch.cuda.get_rng_state_all()),temporary);temporary.replace(folder/'resume-latest.pt')
            checkpoint=folder/f'epoch-{epoch}.pt';spec={k:config[k] for k in ('backbone','revision','cache_dir')}
            spec.update(id=f'encoder-ettin-mixed-v3-c-epoch-{epoch}',run='encoder-ettin-mixed-v3-c',adapter='prose_detector.backend.token_adapter:TokenEttinAdapter',adapter_sha256=file_sha(Path(__file__).parents[1]/'backend/token_adapter.py'),checkpoint=str(checkpoint),checkpoint_sha256=file_sha(checkpoint),output_type='token_evidence',input_policy='encoder-layout-v2',train_words=200,cutoff=.5,batch_size=8)
            model.eval();LiveTokenAdapter.active=(model,tokenizer);live=spec|dict(adapter='prose_detector.training.token_c_runtime:LiveTokenAdapter',adapter_sha256=file_sha(__file__))
            backend=DetectorBackend(LiveRegistry(dict(schema_version=1,models=[live])),root/'word-scores.sqlite')
            try:
                prefill(backend,spec['id'],dev);raw,_=evaluate(root,backend,spec['id'],dev,f'development-epoch-{epoch}-raw')
                human=[r for r in raw if r['kind']=='human'];points=dict(primary_prose_zero=cutoff([r for r in human if r['genre']!='poetry'],0),all_human_zero=cutoff(human,0))
                save(folder/f'epoch-{epoch}-operating-points.json',points)
                for name,point in points.items():
                    backend.registry.models[spec['id']]['cutoff']=point['cutoff'];records,_=evaluate(root,backend,spec['id'],dev,f'development-epoch-{epoch}-{name}')
                    if name=='primary_prose_zero':decision=epoch_decision(records,epoch,point['cutoff'],baseline_spill)
            finally:backend.close();LiveTokenAdapter.active=None
            spec['cutoff']=points['primary_prose_zero']['cutoff'];decision.update(model=spec,operating_points=points,training_seconds=seconds,tokens=tokens,epoch_exposure_ids_sha256=digest('\n'.join(rows[i]['id'] for i in order)))
            decisions.append(decision);save(folder/'decisions.json',decisions)
            if best is None or decision_key(decision)>decision_key(best):best=decision
        save(folder/'selected.json',best);model.load_state_dict(torch.load(best['model']['checkpoint'],map_location='cpu',weights_only=True),strict=True);model.eval()
        expected=predict_words(model,tokenizer,[r['text'] for r in rows[:4]]);adapter=TokenEttinAdapter(best['model'])
        try:actual=adapter.predict_words([r['text'] for r in rows[:4]])
        finally:adapter.close()
        if [len(x) for x in expected]!=[len(x) for x in actual]:raise ValueError('Token adapter parity shapes differ')
        error=max(abs(a-b) for xs,ys in zip(expected,actual) for a,b in zip(xs,ys));save(folder/'adapter-parity.json',dict(passed=error<1e-8,max_word_score_difference=error,probes=len(expected)))
        if error>=1e-8:raise ValueError('Token checkpoint adapter parity failed')
        LiveTokenAdapter.active=(model,tokenizer);live=best['model']|dict(adapter='prose_detector.training.token_c_runtime:LiveTokenAdapter',adapter_sha256=file_sha(__file__));backend=DetectorBackend(LiveRegistry(dict(schema_version=1,models=[live])),root/'word-scores.sqlite')
        try:
            prefill(backend,live['id'],held)
            for name,point in best['operating_points'].items():
                backend.registry.models[live['id']]['cutoff']=point['cutoff'];evaluate(root,backend,live['id'],held,f'diagnostic-C-{name}',intervals=True)
        finally:backend.close();LiveTokenAdapter.active=None
        save(root/'results/completion.json',dict(model_id=best['model']['id'],eligible=best['eligible'],primary_cutoff=best['cutoff'],poetry_primary=False,training_completed=True,checkpoints_retained=True,no_model_promoted=True,primary_nonpoetry=True))
        save(root/'state.json',dict(state='complete',stage='awaiting_C_results_review',at_unix=time.time(),selected_model=best['model']['id']))
    finally:del model,optimizer;torch.cuda.empty_cache()


def main():
    import fcntl
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);args=p.parse_args()
    with (args.root/'job.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (args.root/'C').exists():raise RuntimeError('Preserve existing C state; no blind restart')
        try:execute(args.root)
        except BaseException as error:save(args.root/'state.json',dict(state='failed',error_type=type(error).__name__,message=str(error)[:500],at_unix=time.time()));raise


if __name__=='__main__':main()
