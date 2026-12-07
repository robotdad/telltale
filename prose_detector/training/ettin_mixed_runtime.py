"""Detached, dependency-gated A/B training. Localization is never launched here."""
import argparse
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import random
import shutil
import time
import traceback

from prose_detector.backend.registry import Registry,file_sha
from prose_detector.backend.service import DetectorBackend
from prose_detector.backend.scanner import document,windows,digest
from prose_detector.backend.benchmark import metrics,band
from prose_detector.training.mixed_ab_common import grouped_order,binary_metrics,facets,development_decision,selection_key,bootstrap


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def save(p,value):
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8');tmp.replace(p)
def jl(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows),encoding='utf-8');tmp.replace(p)


class LiveEttinAdapter:
    active=None
    def __init__(self,spec):
        if self.active is None:raise RuntimeError('Live adapter is only valid inside the approved trainer')
        self.model,self.tokenizer=self.active
    def predict(self,texts):
        import torch
        result=[]
        for start in range(0,len(texts),8):
            encoded=self.tokenizer(texts[start:start+8],padding=True,truncation=False,return_tensors='pt')
            if encoded['input_ids'].shape[1]>7999:raise ValueError('Evaluation context exceeds preflight limit')
            with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                result+=self.model(**encoded.to('cuda')).logits.float().softmax(-1)[:,1].cpu().tolist()
        return result
    def close(self):pass


def evaluate(root,model,tokenizer,spec,rows,name,intervals=False):
    model.eval();LiveEttinAdapter.active=(model,tokenizer)
    evaluation_spec=spec|dict(adapter='prose_detector.training.ettin_mixed_runtime:LiveEttinAdapter',adapter_sha256=file_sha(__file__))
    class LiveRegistry(Registry):
        def create(self,key):return LiveEttinAdapter(self.spec(key))
    registry=LiveRegistry(dict(schema_version=1,models=[evaluation_spec]));backend=DetectorBackend(registry,root/'evaluation-scores.sqlite')
    key=spec['id'];unique={}
    for row in rows:
        doc=document(row['text']);planned=windows(doc,200,form='verse' if row['genre']=='poetry' else 'prose',short_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported')
        for w in planned:unique.setdefault(w['window_id'],w['text'])
    # Score all unique windows in batches; subsequent API calls hit this exact cache.
    try:
        backend.predict(key,list(unique.values()));records=[]
        for i,row in enumerate(rows):
            response=backend.analyze(dict(text=row['text'],model_ids=[key],window_words=200,form='verse' if row['genre']=='poetry' else 'prose',short_text_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported'))['results'][key]
            records.append({k:v for k,v in row.items() if k not in ('text','spans')}|dict(model_id=key,window_words=200,canonical_words=response['canonical_words'],status=response['status'],document_score=response['document_score'],flagged=response['flagged'],ai_span_band=band(row['ai_words']),**metrics(row,response)))
            if i%500==0:save(root/'state.json',dict(state='running',stage='evaluation',model_id=key,panel=name,documents=i+1,total=len(rows),at_unix=time.time()))
        jl(root/'results'/f'{name}-predictions.jsonl',records)
        result=dict(model_id=key,panel=name,cutoff=.5,overall=binary_metrics(records),facets=facets(records),diagnostic_only=name.startswith('diagnostic'),natural_short_reported_separately=True)
        result['length_conditions']={condition:binary_metrics([r for r in records if (r['canonical_words']<180)==(condition=='whole_short')]) for condition in ('nominal_or_longer','whole_short')}
        if intervals:
            result['grouped_intervals']={panel:bootstrap([r for r in records if r['panel']==panel]) for panel in sorted({r['panel'] for r in records})}
        save(root/'results'/f'{name}-metrics.json',result)
        errors=[r for r in records if r['status']!='scored' or (r['kind']=='human' and r['flagged']) or (r['kind']!='human' and not r['flagged']) or r['highlighted_human_characters']>0]
        jl(root/'results'/f'{name}-errors.jsonl',errors)
        return records,result
    finally:backend.close();LiveEttinAdapter.active=None


def dependency_ready(config):
    root=Path(config['dependency_root']);state=read(root/'mixed-run-state.json')
    if state['state']=='failed':raise RuntimeError('Gemma dependency failed; training was not started')
    if state['state']!='complete':return False
    for model in config['dependency_models']:
        path=root/'full'/f'{model}-window-200-metrics.json'
        if not path.exists():return False
        if read(path)['slices'][0]['documents']!=9358:raise ValueError('Incomplete Gemma comparison')
    return True


def baseline_gate(config,dev):
    selected={r['id'] for r in dev if r['kind']=='mixed' and r['selection_eligible']}
    path=Path(config['dependency_root'])/'full/encoder-ettin-layout-v2-head-500-window-200.jsonl'
    hc=hf=0;found=set()
    for row in lines(path):
        if row['id'] in selected:hc+=row['human_characters'];hf+=row['highlighted_human_characters'];found.add(row['id'])
    if found!=selected or not hc:raise ValueError('Conservative baseline does not match development selection panel')
    return dict(model_id='encoder-ettin-layout-v2-head-500',window_words=200,cutoff=.5,mixed_documents=len(found),human_characters=hc,highlighted_human_characters=hf,fraction=hf/hc,source_sha256=file_sha(path))


def run_training(root,config,arm,dev,held,gate):
    import numpy as np
    import torch
    from transformers import AutoModelForSequenceClassification,AutoTokenizer
    folder=root/arm;folder.mkdir(exist_ok=True)
    if (folder/'finished.json').exists():return read(folder/'finished.json')
    if (folder/'epoch-1.pt').exists():raise RuntimeError('Interrupted arm requires explicit resume-state verification; no blind restart')
    rows=lines(root/f'train-{arm}.jsonl')
    if len(rows)!=config['manifest_counts'][arm] or any(r['split']!='train' or r.get('exclusion_reasons') for r in rows):raise ValueError('Training population differs from approved manifest')
    for r in rows:
        if digest(r['text'])!=r['text_sha256']:raise ValueError('Training input changed')
    for label in (0,1):
        if abs(sum(r['weight'] for r in rows if r['label']==label)-len(rows)/2)>1e-6:raise ValueError('Class loss is unbalanced')
    random.seed(42);np.random.seed(42);torch.manual_seed(42);torch.cuda.manual_seed_all(42);torch.set_num_threads(8)
    tokenizer=AutoTokenizer.from_pretrained(config['backbone'],revision=config['revision'],cache_dir=config['cache_dir'],local_files_only=True)
    encoded=[tokenizer(r['text'],truncation=False)['input_ids'] for r in rows]
    if max(map(len,encoded))>config['max_tokens']:raise ValueError('Preflight context differs from runtime tokenizer')
    model=AutoModelForSequenceClassification.from_pretrained(config['backbone'],revision=config['revision'],num_labels=2,cache_dir=config['cache_dir'],local_files_only=True,attn_implementation='sdpa')
    initial_head={k:v.detach().float().numpy().tobytes() for k,v in model.state_dict().items() if not k.startswith(model.base_model_prefix+'.')}
    if not initial_head:raise ValueError('Could not identify classification-head initialization')
    import hashlib
    initial_head_hash=hashlib.sha256(b''.join(initial_head[k] for k in sorted(initial_head))).hexdigest()
    save(folder/'initialization.json',dict(backbone=config['backbone'],revision=config['revision'],classifier_sha256=initial_head_hash,seed=42,training_units=len(rows),tokens=sum(map(len,encoded)),torch=torch.__version__,gpu=torch.cuda.get_device_name()))
    if arm=='B' and read(root/'A/initialization.json')['classifier_sha256']!=initial_head_hash:raise ValueError('A/B initial heads differ')
    model.float().cuda();optimizer=torch.optim.AdamW(model.parameters(),lr=config['learning_rate'],weight_decay=config['weight_decay']);decisions=[];best=None;started=time.monotonic()
    try:
        for epoch in range(1,config['epochs']+1):
            order=grouped_order(rows,epoch);model.train();optimizer.zero_grad(set_to_none=True);tokens=0;epoch_start=time.monotonic()
            for start in range(0,len(order),config['effective_batch']):
                group=order[start:start+config['effective_batch']]
                for offset in range(0,len(group),config['microbatch']):
                    indices=group[offset:offset+config['microbatch']];batch=tokenizer.pad(dict(input_ids=[encoded[i] for i in indices]),return_tensors='pt').to('cuda')
                    labels=torch.tensor([rows[i]['label'] for i in indices],device='cuda');weights=torch.tensor([rows[i]['weight'] for i in indices],device='cuda')
                    with torch.autocast('cuda',dtype=torch.bfloat16):
                        logits=model(**batch).logits.float();loss=(torch.nn.functional.cross_entropy(logits,labels,reduction='none')*weights).sum()/len(group)
                    loss.backward();tokens+=sum(len(encoded[i]) for i in indices)
                torch.nn.utils.clip_grad_norm_(model.parameters(),1);optimizer.step();optimizer.zero_grad(set_to_none=True)
                if start%320==0:save(root/'state.json',dict(state='running',stage='training',arm=arm,epoch=epoch,examples=start+len(group),total=len(rows),tokens_per_second=tokens/max(.001,time.monotonic()-epoch_start),at_unix=time.time()))
            training_seconds=time.monotonic()-epoch_start
            temporary=folder/f'epoch-{epoch}.pt.tmp';torch.save(model.state_dict(),temporary);temporary.replace(folder/f'epoch-{epoch}.pt')
            temporary=folder/'resume-latest.pt.tmp';torch.save(dict(epoch=epoch,optimizer=optimizer.state_dict(),python_rng=random.getstate(),numpy_rng=np.random.get_state(),torch_rng=torch.get_rng_state(),cuda_rng=torch.cuda.get_rng_state_all()),temporary);temporary.replace(folder/'resume-latest.pt')
            checkpoint=folder/f'epoch-{epoch}.pt';key=f'encoder-ettin-mixed-v3-{arm.lower()}-epoch-{epoch}'
            spec=dict(id=key,backbone=config['backbone'],revision=config['revision'],run='encoder-ettin-mixed-v3-'+arm.lower(),adapter='prose_detector.backend.adapters:EttinAdapter',adapter_sha256=file_sha(Path(__file__).parents[1]/'backend/adapters.py'),checkpoint=str(checkpoint),checkpoint_sha256=file_sha(checkpoint),cache_dir=config['cache_dir'],train_words=200,input_policy='encoder-layout-v2',batch_size=8)
            # Verify retained state reload on identical inputs before development scoring.
            reloaded=torch.load(checkpoint,map_location='cpu',weights_only=True)
            if any(not torch.equal(v.detach().cpu(),reloaded[k]) for k,v in model.state_dict().items()):raise ValueError('Checkpoint reload state differs')
            del reloaded
            before=LiveEttinAdapter.active;LiveEttinAdapter.active=(model,tokenizer);model.eval();probe=LiveEttinAdapter(spec).predict([rows[i]['text'] for i in range(min(8,len(rows)))]);LiveEttinAdapter.active=before
            save(folder/f'epoch-{epoch}-reload.json',dict(exact_state_reload=True,probe_scores=probe,checkpoint_sha256=spec['checkpoint_sha256']))
            records,_=evaluate(root,model,tokenizer,spec,dev,f'development-{arm}-epoch-{epoch}')
            decision=development_decision(records,gate['fraction'],epoch);decision.update(model=spec,training_seconds=training_seconds,tokens=tokens,epoch_exposure_ids_sha256=digest('\n'.join(rows[i]['id'] for i in order)))
            decisions.append(decision);save(folder/'decisions.json',decisions)
            if best is None or selection_key(decision)>selection_key(best):best=decision
            save(root/'state.json',dict(state='running',stage='epoch_complete',arm=arm,epoch=epoch,eligible=decision['eligible'],human_false_flags=decision['human']['human_false_flags'],macro_ai_recall=decision['macro_ai_recall'],at_unix=time.time()))
        chosen=best['model'];save(folder/'selected.json',best)
        state=torch.load(chosen['checkpoint'],map_location='cpu',weights_only=True);model.load_state_dict(state,strict=True);del state
        from prose_detector.backend.adapters import EttinAdapter
        model.eval();LiveEttinAdapter.active=(model,tokenizer);probe_texts=[r['text'] for r in rows[:8]]
        expected=LiveEttinAdapter(chosen).predict(probe_texts);adapter=EttinAdapter(chosen)
        try:actual=adapter.predict(probe_texts)
        finally:adapter.close();LiveEttinAdapter.active=None
        difference=max(abs(a-b) for a,b in zip(expected,actual));flips=sum((a>=.5)!=(b>=.5) for a,b in zip(expected,actual))
        save(folder/'adapter-parity.json',dict(passed=difference<.001 and flips==0,maximum_absolute_difference=difference,decision_flips=flips,probes=len(expected),checkpoint_sha256=chosen['checkpoint_sha256']))
        if difference>=.001 or flips:raise ValueError('Selected checkpoint differs through retained backend adapter')
        held_records,_=evaluate(root,model,tokenizer,chosen,held,f'diagnostic-{arm}',intervals=True)
        report=dict(arm=arm,selected=best,eligible=best['eligible'],default_detector_changed=False,localization_started=False,cutoff=.5,diagnostic=binary_metrics(held_records),seconds=time.monotonic()-started)
        save(folder/'finished.json',report);return report
    finally:
        del model,optimizer;torch.cuda.empty_cache()


def execute(root):
    os.umask(0o077);config=read(root/'run-config.json')
    if not config['execution_authorized'] or config['authorized_arms']!=['A','B'] or config['localization_authorized'] or config['cutoff']!=.5:raise ValueError('Run does not match A/B-only authorization')
    for name,digest_value in read(root/'bundle-manifest.json').items():
        if file_sha(root/name)!=digest_value:raise ValueError('Launch bundle changed: '+name)
    while not dependency_ready(config):
        save(root/'state.json',dict(state='queued',stage='waiting_for_gemma',at_unix=time.time(),training_started=False));time.sleep(60)
    if shutil.disk_usage(root).free<config['minimum_free_bytes']:raise RuntimeError('Free disk reserve insufficient')
    # No CUDA/model import occurs before the completed Gemma dependency.
    all_eval=lines(root/'original-evaluation.jsonl')+lines(root/'mixed-evaluation.jsonl')
    dev=[r for r in all_eval if r['split']=='development'];held=[r for r in all_eval if r['split']!='development'];gate=baseline_gate(config,dev)
    save(root/'dev-gate-baseline.json',gate);save(root/'evaluation-population.json',dict(development=len(dev),diagnostic=len(held),human_development=sum(r['kind']=='human' for r in dev),selection_eligible_development=sum(r['selection_eligible'] for r in dev)))
    finished=[]
    for arm in config['authorized_arms']:
        if sum(p.stat().st_size for p in root.rglob('*.pt'))>config['maximum_run_checkpoint_bytes']:raise RuntimeError('Checkpoint size budget exceeded')
        finished.append(run_training(root,config,arm,dev,held,gate))
    save(root/'results/comparison.json',dict(arms=finished,cutoff=.5,localization_authorized=False,localization_started=False,training_completed=True,opened_tests_are_diagnostic=True))
    save(root/'state.json',dict(state='complete',stage='awaiting_user_review_before_localization',arms=['A','B'],at_unix=time.time(),localization_started=False))


def main():
    import fcntl
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);args=p.parse_args();args.root.mkdir(parents=True,exist_ok=True)
    with (args.root/'job.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:execute(args.root)
        except BaseException as error:
            save(args.root/'state.json',dict(state='failed',error_type=type(error).__name__,message=str(error)[:500],at_unix=time.time(),localization_started=False));raise


if __name__=='__main__':main()
