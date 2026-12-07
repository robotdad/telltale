"""Five-minute metadata-only C collection; source text/labels/weights stay private."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.training.collect_mixed_ab import EXPORTER as AB_EXPORTER,save

PUBLIC=REPO_ROOT/'data/experiments/ettin-mixed-v3-c'
PRIVATE=LOCAL_DATA/'experiments/ettin-mixed-v3-c'
EXPORTER=AB_EXPORTER.replace('/ettin-mixed-v3-ab','/ettin-mixed-v3-c').replace("['state.json','launch-receipt.json','dev-gate-baseline.json','evaluation-population.json']","['state.json','launch-receipt.json','baseline.json','token-preflight.json']").replace("for arm in ['A','B']:","for arm in ['C']:").replace("paths += sorted((root/arm).glob('epoch-*-reload.json'))","paths += sorted((root/arm).glob('epoch-*-operating-points.json'))")


def allowed(name):
    p=Path(name)
    if p.is_absolute() or '..' in p.parts:return False
    if name in ('state.json','launch-receipt.json','baseline.json','token-preflight.json'):return True
    if len(p.parts)==2 and p.parts[0]=='C':return p.name in ('decisions.json','selected.json','adapter-parity.json') or (p.name.startswith('epoch-') and p.name.endswith('-operating-points.json'))
    return len(p.parts)==2 and p.parts[0]=='results' and p.suffix in ('.json','.jsonl')


def render():
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    state=read(PUBLIC/'state.json') if (PUBLIC/'state.json').exists() else dict(state='pending')
    text=['# Ettin C mixed-token experiment','',f'Run state: {state["state"]}. Stage: {state.get("stage","pending")}.', '',
        'C starts from encoder-ettin-mixed-v3-b-epoch-2 and learns a new token head plus encoder adaptation. Training uses all 16,144 frozen windows: 8,322 mixed and 7,822 pure replay/controls. Existing balanced training weights are retained. No source text/token IDs/labels or checkpoints enter Git.', '',
        'Primary selection uses the five nonpoetry genres. Its cutoff is selected on development human prose/correspondence for zero observed flags; poetry remains trained and separately reported. An all-human-zero cutoff is also selected on development only. Epoch selection favors precision-weighted AI-character F0.5 and constrains human-character spill against B at the same primary operating point. Previously opened tests remain diagnostic.', '',
        '| Epoch | Primary cutoff | Human dev prose flags | Mixed AI-character F0.5 (macro) | Mixed human-character spill | Gate |','| --- | ---: | ---: | ---: | ---: | --- |']
    if (PUBLIC/'C/decisions.json').exists():
        for d in read(PUBLIC/'C/decisions.json'):
            text.append(f'| {d["epoch"]} | {d["cutoff"]!r} | {d["human"]["human_false_flags"]}/{d["human"]["human_documents"]} | {d["primary_macro_character_f05"]:.2%} | {(d["mixed"]["human_character_false_highlight_fraction"] or 0):.2%} | {d["eligible"]} |')
    for point in ['primary_prose_zero','all_human_zero']:
        p=PUBLIC/'results'/f'diagnostic-C-{point}-metrics.json'
        if not p.exists():continue
        r=read(p);h=r['primary_human'];mixed=r['primary_mixed']
        text+=['',f'## {point}', '',f'Model {r["model_id"]}; cutoff {r["cutoff"]!r}. Human nonpoetry flags: {h["human_false_flags"]}/{h["human_documents"]}. Mixed nonpoetry clear-subset character precision: {mixed["ai_character_precision"]}; recall: {mixed["ai_character_recall"]}; human-character spill: {mixed["human_character_false_highlight_fraction"]}.', '',
            '| Panel | Human flags / humans | AI detected / supported | Unsupported | Human-character spill |','| --- | ---: | ---: | ---: | ---: |']
        for f in r['facets']:
            if f['fields']==['panel']:text.append(f'| {f["values"][0]} | {f["human_false_flags"]}/{f["human_documents"]} | {f["ai_detected"]}/{f["ai_documents"]} | {f["unsupported"]} | {(f["human_character_false_highlight_fraction"] or 0):.2%} |')
        text+=['', '| Exact generator ID | Genre | Mixed detected / supported |','| --- | --- | ---: |']
        for f in r['facets']:
            if f['fields']==['panel','generator','genre'] and f['values'][0]=='mixed':text.append(f'| {f["values"][1]} | {f["values"][2]} | {f["ai_detected"]}/{f["ai_documents"]} |')
        text+=['','Per-genre character precision/recall, precision-weighted F0.5, human false highlights and boundary metrics are in the metrics JSON; all error IDs and highlight coordinates are in the metadata JSONL files. Poetry is retained in these tables and separately summarized.','']
    text+=['', 'Boundary tolerance is 20 words; boundary distance is conditional on a predicted boundary and accompanied by missed-boundary counts. Model scores/highlights are evidence, not calibrated authorship probabilities or explanations of linguistic causes. Word-score caches remain private for later re-thresholding. No further training or deployment follows automatically.','']
    tmp=PUBLIC/'REPORT.md.tmp';tmp.write_text('\n'.join(text),encoding='utf-8');tmp.replace(PUBLIC/'REPORT.md')


def collect():
    PUBLIC.mkdir(parents=True,exist_ok=True);path=PUBLIC/'download-hashes.json';known=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    command='python3 -c '+shlex.quote(EXPORTER)
    result=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=10','training-host',command],input=json.dumps(known).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    if result.returncode:
        PRIVATE.mkdir(parents=True,exist_ok=True);(PRIVATE/'collector-ssh-error.log').write_bytes(result.stderr);raise RuntimeError('C metadata collection failed; private SSH error saved')
    for name,item in json.loads(result.stdout)['files'].items():
        if not allowed(name):raise ValueError('C result path is not allowlisted')
        data=item['text'].encode('utf-8')
        if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('C result hash mismatch')
        p=PUBLIC/name;p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_bytes(data);tmp.replace(p);known[name]=item['sha256']
    save(path,known);render()
    return json.loads((PUBLIC/'state.json').read_text(encoding='utf-8'))['state'] if (PUBLIC/'state.json').exists() else 'pending'


def commit():
    files=[p.relative_to(REPO_ROOT).as_posix() for p in PUBLIC.rglob('*') if p.is_file() and not p.name.endswith('.tmp')]
    subprocess.run(['git','add','--',*files],cwd=REPO_ROOT,check=True)
    if subprocess.run(['git','diff','--cached','--quiet','--',*files],cwd=REPO_ROOT).returncode:subprocess.run(['git','commit','--only','-m','Record completed Ettin C token-localization experiment','--',*files],cwd=REPO_ROOT,check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--watch',action='store_true');p.add_argument('--commit-on-complete',action='store_true');args=p.parse_args();failures=0
    while True:
        try:state=collect();failures=0
        except Exception as error:
            failures+=1;save(PUBLIC/'collector-status.json',dict(state='collection_error',message=str(error),consecutive_failures=failures,at_unix=time.time()))
            if not args.watch or failures>=3:raise
            time.sleep(300);continue
        save(PUBLIC/'collector-status.json',dict(state=state,text_downloaded=False,at_unix=time.time()))
        if state in ('complete','failed'):
            if args.commit_on_complete:commit()
            return
        if not args.watch:return
        time.sleep(300)


if __name__=='__main__':main()
