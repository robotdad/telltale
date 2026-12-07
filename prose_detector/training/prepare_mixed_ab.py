"""Freeze the user-authorized A/B launch bundle without starting training."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import tarfile

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.training.mixed_preflight import read,lines,sha,save,jl
from prose_detector.models.encoder_input import canonical_text


def prepare():
    run='ettin-mixed-v3-ab';private=LOCAL_DATA/'experiments'/run;public=REPO_ROOT/'data/experiments'/run
    if private.exists():raise FileExistsError('Preserve the existing authorized run bundle')
    private.mkdir(parents=True);public.mkdir(parents=True,exist_ok=True)
    preflight=REPO_ROOT/'data/experiments/ettin-mixed-v3-preflight-v3';proof=read(preflight/'summary.json')
    if read(preflight/'integrity-receipt.json')['status']!='passed':raise ValueError('Preflight has not passed')
    for name,digest in proof['hashes'].items():
        if sha((REPO_ROOT/name).read_bytes())!=digest:raise ValueError('Preflight evidence changed: '+name)
    for arm in ('A','B'):
        source=LOCAL_DATA/'experiments/ettin-mixed-v3-preflight-v3'/f'{arm}-passages.private.jsonl'
        shutil.copyfile(source,private/f'train-{arm}.jsonl')
    index={r['unit_id']:r for r in lines(REPO_ROOT/'data/collections/generated-representative-v2/generated-index.jsonl')}
    active=set(read(REPO_ROOT/'configs/ettin-mixed-v3-plan.json')['primary_generator_ids']);original=[]
    for path in [LOCAL_DATA/'experiments/encoder-ettin-layout-v2/inputs.jsonl',LOCAL_DATA/'experiments/encoder-ettin-layout-v2/locked-test-inputs.jsonl']:
        for row in lines(path):
            if row['split'] not in ('development','internal_test','challenge_test','source_challenge'):continue
            generator=index[row['unit']]['requested_model'] if row['label'] else None
            if row['label'] and generator not in active:continue
            text=canonical_text(row['views']['200']);n=len(text.split());kind='ai' if row['label'] else 'human'
            original.append(dict(id='original:'+row['unit'],parent_unit_id=row['unit'],group=row['group'],kind=kind,panel='original',text=text,text_sha256=sha(text.encode()),genre=row['genre'],split=row['split'],generator=generator,condition=row['condition'],copying_status='original_frozen',selection_eligible=True,ai_words=n if row['label'] else 0,spans=[dict(origin=kind,start=0,end=len(text))]))
    if len({r['id'] for r in original})!=len(original):raise ValueError('Duplicate original evaluation ID')
    jl(private/'original-evaluation.jsonl',original)
    copies={};validation=REPO_ROOT/'data/mixed-text-v1/full-600-200-v1/validation-completed-v1'
    for path in validation.glob('*/*/copying-results.jsonl'):
        for r in lines(path):copies[path.parent.name,r['model_key'],r['custom_id']]=r
    mixed=[]
    for row in lines(LOCAL_DATA/'document-backend-v1/documents.jsonl'):
        row['panel']={'human':'human_control','ai':'conditional_isolated','mixed':'mixed'}[row['kind']]
        if row['kind']=='human':row['selection_eligible']=True
        else:
            key=row['id'].split(':',2)[1];copy=copies.get((row['selected_run'],key,row['selected_custom_id']))
            # The immutable AI-only row hashes the exact provider body; mixed rows carry its span hash.
            expected=row['text_sha256'] if row['kind']=='ai' else next(s['sha256'] for s in row['spans'] if s['origin']=='ai')
            if not copy or copy['output_sha256']!=expected or copy['model']!=row['generator']:raise ValueError('Evaluation copying annotation mismatch')
            clear=not(copy['withheld_flag'] or copy['visible_flag']) and copy['withheld_assessable']
            row['copying_status']='no_overlap_flag' if clear else 'unresolved_overlap_or_unassessable'
            row['selection_eligible']=clear
        mixed.append(row)
    jl(private/'mixed-evaluation.jsonl',mixed)
    jl(public/'evaluation-index.jsonl',[{k:v for k,v in r.items() if k not in ('text','spans')} for r in original+mixed])
    config=dict(run=run,execution_authorized=True,authorized_arms=['A','B'],localization_authorized=False,cutoff=.5,threshold_decision='Keep fixed raw 0.5 to isolate training changes; zero-human-false-flag development gate and conservative-baseline mixed-human-highlight constraint. No threshold fitting.',backbone='jhu-clsp/ettin-encoder-400m',revision='7662476d60abb071a5bd319c9f3074f3072c062d',cache_dir='/local/telltale/experiments/encoder-ettin-layout-v2/cache',dependency_root='/local/telltale/experiments/document-backend-v1',dependency_models=['gemma-layout-v2-head-500','gemma-layout-v2-head-200'],epochs=3,learning_rate=2e-5,weight_decay=.01,microbatch=2,effective_batch=32,seed=42,window_words=200,max_tokens=7999,bootstrap_replicates=2000,minimum_free_bytes=200*1024**3,maximum_run_checkpoint_bytes=26*1024**3,manifest_counts={a:proof['arms'][a]['total'] for a in ('A','B')},evaluation_counts={panel:dict(Counter(r['split'] for r in original+mixed if r['panel']==panel)) for panel in ['original','human_control','conditional_isolated','mixed']})
    save(private/'run-config.json',config);save(public/'run-config.json',config)
    modules=['__init__.py','__main__.py','commands.json','common/__init__.py','common/paths.py','models/__init__.py','models/encoder_input.py','backend/__init__.py','backend/registry.py','backend/scanner.py','backend/service.py','backend/adapters.py','backend/benchmark.py','training/__init__.py','training/mixed_ab_common.py','training/ettin_mixed_runtime.py']
    for name in modules:
        target=private/'code/prose_detector'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(REPO_ROOT/'prose_detector'/name,target)
    paths=[p for p in private.rglob('*') if p.is_file()];manifest={p.relative_to(private).as_posix():sha(p.read_bytes()) for p in paths};save(private/'bundle-manifest.json',manifest);save(public/'bundle-manifest.json',manifest)
    archive=private/'launch-bundle.tar.gz'
    with tarfile.open(archive,'w:gz') as out:
        for p in paths+[private/'bundle-manifest.json']:out.add(p,arcname=p.relative_to(private).as_posix(),recursive=False)
    save(public/'launch-bundle-receipt.json',dict(archive_sha256=sha(archive.read_bytes()),files=len(manifest)+1,private_text=True,human_text_in_git=False,localization_inputs_included=False))
    print(json.dumps(dict(bundle=str(archive),counts=config['manifest_counts'],evaluation=config['evaluation_counts']),indent=2))


def refresh_code():
    private=LOCAL_DATA/'experiments/ettin-mixed-v3-ab';public=REPO_ROOT/'data/experiments/ettin-mixed-v3-ab'
    if (public/'launch-receipt.json').exists():raise RuntimeError('Already launched; code changes require a new run')
    manifest=read(private/'bundle-manifest.json')
    for name,digest in manifest.items():
        if not name.startswith('code/') and sha((private/name).read_bytes())!=digest:raise ValueError('Prepared input changed: '+name)
    for name in manifest:
        if name.startswith('code/prose_detector/'):shutil.copyfile(REPO_ROOT/name.removeprefix('code/'),private/name)
    manifest={name:sha((private/name).read_bytes()) for name in manifest};save(private/'bundle-manifest.json',manifest);save(public/'bundle-manifest.json',manifest)
    archive=private/'launch-bundle.tar.gz'
    with tarfile.open(archive,'w:gz') as out:
        for name in [*manifest,'bundle-manifest.json']:out.add(private/name,arcname=name,recursive=False)
    save(public/'launch-bundle-receipt.json',dict(archive_sha256=sha(archive.read_bytes()),files=len(manifest)+1,private_text=True,human_text_in_git=False,localization_inputs_included=False))
    print(json.dumps(dict(refreshed_code=True,archive_sha256=sha(archive.read_bytes()))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--refresh-code',action='store_true');args=p.parse_args()
    refresh_code() if args.refresh_code else prepare()
