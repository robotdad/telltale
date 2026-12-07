"""Freeze the explicitly authorized C-only private bundle and prospective protocol."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import tarfile

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.training.mixed_preflight import read,lines,sha,save


def pack(root,public):
    modules=['__init__.py','__main__.py','commands.json','common/__init__.py','common/paths.py','models/__init__.py','models/encoder_input.py','backend/__init__.py','backend/registry.py','backend/scanner.py','backend/service.py','backend/adapters.py','backend/benchmark.py','backend/token_scanner.py','backend/token_adapter.py','evaluation/__init__.py','evaluation/threshold_tradeoff.py','training/__init__.py','training/mixed_ab_common.py','training/ettin_mixed_runtime.py','training/token_c_common.py','training/token_c_runtime.py']
    for name in modules:
        p=root/'code/prose_detector'/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(REPO_ROOT/'prose_detector'/name,p)
    paths=[root/n for n in ['train-C.jsonl','original-evaluation.jsonl','mixed-evaluation.jsonl','run-config.json']]+[root/'code/prose_detector'/n for n in modules]
    manifest={p.relative_to(root).as_posix():sha(p.read_bytes()) for p in paths};save(root/'bundle-manifest.json',manifest);save(public/'bundle-manifest.json',manifest)
    archive=root/'launch-bundle.tar.gz'
    with tarfile.open(archive,'w:gz') as out:
        for p in paths+[root/'bundle-manifest.json']:out.add(p,arcname=p.relative_to(root).as_posix(),recursive=False)
    save(public/'bundle-receipt.json',dict(sha256=sha(archive.read_bytes()),files=len(manifest)+1,private_text_and_token_labels=True,human_text_in_git=False))


def prepare(refresh=False):
    root=LOCAL_DATA/'experiments/ettin-mixed-v3-c';public=REPO_ROOT/'data/experiments/ettin-mixed-v3-c'
    if root.exists():
        if not refresh or (public/'launch-receipt.json').exists():raise RuntimeError('Preserve the existing C run; no duplicate launch')
        old=read(root/'bundle-manifest.json')
        for name,digest in old.items():
            if not name.startswith('code/') and sha((root/name).read_bytes())!=digest:raise ValueError('Frozen C input changed')
        pack(root,public);return
    root.mkdir(parents=True);public.mkdir(parents=True,exist_ok=True)
    source=LOCAL_DATA/'experiments/ettin-mixed-v3-preflight-v3/C-training-windows.private.jsonl';preflight=read(REPO_ROOT/'data/experiments/ettin-mixed-v3-preflight-v3/summary.json')
    if sha(source.read_bytes())!=preflight['hashes'][str(source.relative_to(REPO_ROOT))]:raise ValueError('C preflight input changed')
    if read(REPO_ROOT/'data/experiments/ettin-mixed-v3-preflight-v3/integrity-receipt.json')['status']!='passed':raise ValueError('C preflight has not passed')
    shutil.copyfile(source,root/'train-C.jsonl')
    for name in ['original-evaluation.jsonl','mixed-evaluation.jsonl']:shutil.copyfile(LOCAL_DATA/'experiments/ettin-mixed-v3-ab'/name,root/name)
    selected=read(REPO_ROOT/'data/experiments/ettin-mixed-v3-ab/B/selected.json')['model'];rows=lines(root/'train-C.jsonl')
    config=dict(run='ettin-mixed-v3-c',execution_authorized=True,authorized_arm='C',authorization='User: Poetry least concerned but continue to watch; lets do C',backbone=selected['backbone'],revision=selected['revision'],cache_dir=selected['cache_dir'],initial_checkpoint=selected['checkpoint'],initial_checkpoint_sha256=selected['checkpoint_sha256'],initial_model_id=selected['id'],ab_root='/local/telltale/experiments/ettin-mixed-v3-ab',epochs=3,encoder_learning_rate=1e-5,token_head_learning_rate=2e-5,weight_decay=.01,microbatch=2,effective_batch=32,seed=42,training_windows=len(rows),mixed_windows=sum(r['pool']=='mixed' for r in rows),pure_windows=sum(r['pool']=='pure' for r in rows),training_genres=dict(Counter(r['genre'] for r in rows)),preflight_loss_weights_unchanged=True,primary_selection_genres='all existing genres except poetry; poetry retained in training and full secondary reporting',primary_cutoff='lowest tie-preserving cutoff with zero nonpoetry development human document flags',secondary_cutoff='zero all-human development flags including poetry',epoch_objective='highest macro AI-character F0.5 across five nonpoetry clear-copy mixed-development genres; constrain human prose flags to zero and human mixed-character spill to B at the identical primary operating point',no_eligible_epoch='retain best diagnostic epoch, do not promote model',cutoffs_never_selected_on_diagnostics=True,evaluation_counts='same development/opened diagnostic inputs as A/B; unambiguous-copy subsets identified',word_evidence='mean token probabilities per canonical word, mean across overlapping windows; document maximum',probability_conversion='float64 softmax on CPU from BF16-computed logits; scores remain uncalibrated',boundary_tolerance_words=20,original_pure_replay_retained=True,no_new_generation=True,do_not_launch_further_training=True,private_word_score_cache_retained=True)
    save(root/'run-config.json',config);save(public/'run-config.json',config);pack(root,public)
    print(json.dumps(dict(windows=len(rows),bundle=str(root/'launch-bundle.tar.gz'))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--refresh-code',action='store_true');args=p.parse_args();prepare(args.refresh_code)
