"""Collect only allowlisted result metadata from the private DGX Spark comparison."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA

PUBLIC=REPO_ROOT/'data/experiments/document-backend-v1/mixed-run'
PRIVATE=LOCAL_DATA/'document-backend-v1'

# Filter prediction rows on DGX Spark; return metadata, never fixture text or full rows.
EXPORTER=r'''
import json,hashlib,sys
from pathlib import Path
root=Path('/local/telltale/experiments/document-backend-v1')
known=json.load(sys.stdin)
paths=[root/n for n in ['private-transfer-receipt.json','mixed-comparison-launch.json','mixed-run-state.json','adapter-parity.json','comparison-schedule-amendment.json']]
paths += [root/phase/'progress.json' for phase in ['pilot','full']]
for phase in ['pilot','full']:
 for metric in sorted((root/phase).glob('*-metrics.json')):
  paths.append(metric)
  errors=root/'result-metadata'/phase/(metric.name.removesuffix('-metrics.json')+'-errors.jsonl')
  prediction=metric.with_name(metric.name.removesuffix('-metrics.json')+'.jsonl')
  if prediction.exists() and not errors.exists():
   errors.parent.mkdir(parents=True,exist_ok=True)
   temporary=errors.with_suffix('.tmp')
   with temporary.open('w',encoding='utf-8') as output:
    for line in prediction.open(encoding='utf-8'):
     row=json.loads(line)
     wrong=(row['status']!='scored' or (row['kind']=='human' and row['flagged']) or (row['kind']!='human' and not row['flagged']) or row.get('highlighted_human_characters',0)>0)
     if wrong:
      safe={k:row[k] for k in ['id','kind','genre','split','condition','generator','group','parent_unit_id','model_id','window_words','ai_words','ai_span_band','copying_status','status','flagged','document_score','ai_characters','human_characters','highlighted_ai_characters','highlighted_human_characters'] if k in row}
      output.write(json.dumps(safe,ensure_ascii=False,allow_nan=False)+'\n')
   temporary.replace(errors)
  if errors.exists():paths.append(errors)
files={}
for path in paths:
 if not path.exists():continue
 data=path.read_bytes();key=path.relative_to(root).as_posix();digest=hashlib.sha256(data).hexdigest()
 if known.get(key)!=digest:files[key]=dict(sha256=digest,text=data.decode('utf-8'))
print(json.dumps(dict(files=files),ensure_ascii=False,allow_nan=False))
'''


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8');temporary.replace(path)


def allowed(name):
    if name in ('private-transfer-receipt.json','mixed-comparison-launch.json','mixed-run-state.json','adapter-parity.json','comparison-schedule-amendment.json'):return True
    parts=Path(name).parts
    if len(parts)==2 and parts[0] in ('pilot','full') and (parts[1]=='progress.json' or parts[1].endswith('-metrics.json')):return True
    return len(parts)==3 and parts[:2] in (('result-metadata','pilot'),('result-metadata','full')) and parts[2].endswith('-errors.jsonl')


def collect():
    PUBLIC.mkdir(parents=True,exist_ok=True)
    index_path=PUBLIC/'download-hashes.json'
    known=json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {}
    command='python3 -c '+shlex.quote(EXPORTER)
    result=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=10','training-host',command],
        input=json.dumps(known).encode('utf-8'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
    if result.returncode:
        PRIVATE.mkdir(parents=True,exist_ok=True);(PRIVATE/'collector-ssh-error.log').write_bytes(result.stderr)
        raise RuntimeError('Metadata SSH collection failed; see private collector-ssh-error.log')
    payload=json.loads(result.stdout)
    for name,item in payload['files'].items():
        if not allowed(name):raise ValueError('Remote metadata path is not allowlisted')
        target=PUBLIC/name
        if not target.resolve().is_relative_to(PUBLIC.resolve()):raise ValueError('Metadata path escaped result directory')
        data=item['text'].encode('utf-8')
        if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Metadata transport hash mismatch')
        target.parent.mkdir(parents=True,exist_ok=True);temp=target.with_suffix(target.suffix+'.tmp');temp.write_bytes(data);temp.replace(target)
        known[name]=item['sha256']
    save(index_path,known)
    render()
    state_path=PUBLIC/'mixed-run-state.json'
    return json.loads(state_path.read_text(encoding='utf-8')).get('state') if state_path.exists() else 'pending'


def render():
    state_path=PUBLIC/'mixed-run-state.json'
    state=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else dict(state='pending')
    text=['# Full mixed-document comparison','',
        f'Run state: {state.get("state")}. Stage: {state.get("stage","pending")}.',
        'Private text stays on approved research storage. This record contains scores, counts, hashes, offsets and error IDs only.',
        'Each checkpoint is evaluated independently at cutoff 0.5. Copying flags are diagnostic, not adjudicated clean-corpus labels.','']
    if (PUBLIC/'full/progress.json').exists():
        progress=json.loads((PUBLIC/'full/progress.json').read_text(encoding='utf-8'))
        text+=[f'Current full-run progress: {json.dumps(progress,sort_keys=True)}','']
    amendment=PUBLIC/'comparison-schedule-amendment.json'
    if amendment.exists():
        plan=json.loads(amendment.read_text(encoding='utf-8'))
        text+=['Execution amendment: finish both Gemma checkpoint comparisons at 200-word windows only. Remaining Gemma 500-word window cells are skipped by user instruction. Completed Ettin 500-word results remain retained.',
               f'Effective full result cells: {plan["expected_retained_full_cells"]}; no inference settings, source fixtures, checkpoints or cutoff changed.','']
    for phase in ['pilot','full']:
        text += [f'## {phase.capitalize()} results','',
            '| Detector checkpoint version | Window | Human flags | Mixed detected | AI controls detected | Unsupported | Mixed AI-character recall | Mixed human-character false highlights |',
            '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
        for path in sorted((PUBLIC/phase).glob('*-metrics.json')):
            result=json.loads(path.read_text(encoding='utf-8'));slices=result['slices']
            by_kind={s['value']:s for s in slices if s['dimension']=='kind'}
            human=by_kind.get('human',{});mixed=by_kind.get('mixed',{});ai=by_kind.get('ai',{});overall=slices[0]
            recall=mixed.get('ai_character_recall');false=mixed.get('human_character_false_highlight_fraction')
            percent=lambda v:f'{100*v:.2f}%' if v is not None else 'n/a'
            text.append(f'| {result["model"]["id"]} | {result["window_words"]} | {human.get("human_false_flags",0)}/{human.get("human_documents",0)} | {mixed.get("ai_detected",0)}/{mixed.get("ai_documents",0)} | {ai.get("ai_detected",0)}/{ai.get("ai_documents",0)} | {overall["unsupported"]} | {percent(recall)} | {percent(false)} |')
        text+=['']
    text+=['Metrics retain split, genre, generator, condition, copying-status and actual AI-span-length slices. Whole-short natural forms and unsupported inputs remain explicit. Document counts share parent/source groups; these are not independent population estimates. The error inventory includes unsupported/missed AI cases, human document flags and any highlighted human characters.','']
    temp=PUBLIC/'REPORT.md.tmp';temp.write_text('\n'.join(text),encoding='utf-8');temp.replace(PUBLIC/'REPORT.md')


def commit_results():
    files=[p for p in PUBLIC.rglob('*') if p.is_file() and not p.name.endswith('.tmp')]
    relative=[p.relative_to(REPO_ROOT).as_posix() for p in files]
    subprocess.run(['git','add','--',*relative],cwd=REPO_ROOT,check=True)
    changed=subprocess.run(['git','diff','--cached','--quiet','--',*relative],cwd=REPO_ROOT)
    if changed.returncode:
        subprocess.run(['git','commit','--only','-m','Record completed full mixed document comparison','--',*relative],cwd=REPO_ROOT,check=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--watch',action='store_true');parser.add_argument('--commit-on-complete',action='store_true');args=parser.parse_args()
    failures=0
    while True:
        try:state=collect()
        except Exception as error:
            failures+=1
            save(PUBLIC/'collector-status.json',dict(state='collection_error',error_type=type(error).__name__,message=str(error),consecutive_failures=failures,at_unix=time.time()))
            if not args.watch or failures>=3:raise
            time.sleep(60);continue
        failures=0
        save(PUBLIC/'collector-status.json',dict(state=state,at_unix=time.time(),text_downloaded=False))
        if state in ('complete','failed'):
            if args.commit_on_complete:commit_results()
            return
        if not args.watch:return
        time.sleep(60)


if __name__=='__main__':main()
