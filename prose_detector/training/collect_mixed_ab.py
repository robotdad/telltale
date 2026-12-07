"""Low-frequency metadata collection/reporting for A/B; no source text or weights."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA

PUBLIC=REPO_ROOT/'data/experiments/ettin-mixed-v3-ab'
PRIVATE=LOCAL_DATA/'experiments/ettin-mixed-v3-ab'
EXPORTER=r'''
from pathlib import Path
import hashlib,json,sys
root=Path('/local/telltale/experiments/ettin-mixed-v3-ab');known=json.load(sys.stdin)
paths=[root/n for n in ['state.json','launch-receipt.json','dev-gate-baseline.json','evaluation-population.json']]
for arm in ['A','B']:
 paths += [root/arm/n for n in ['initialization.json','decisions.json','selected.json','adapter-parity.json','finished.json']]
 paths += sorted((root/arm).glob('epoch-*-reload.json'))
paths += sorted((root/'results').glob('*.json'));paths += sorted((root/'results').glob('*.jsonl'))
bad={'text','ai_text','prompt','content','views','token_ids','token_labels','input_ids','exact_request_body','optimizer','python_rng'}
def guard(value):
 if isinstance(value,dict):
  if bad & value.keys():raise ValueError('Source-bearing field in result metadata')
  for v in value.values():guard(v)
 elif isinstance(value,list):
  for v in value:guard(v)
files={}
for p in paths:
 if not p.exists():continue
 data=p.read_bytes();key=p.relative_to(root).as_posix();h=hashlib.sha256(data).hexdigest()
 if known.get(key)==h:continue
 value=[json.loads(s) for s in data.decode('utf-8').splitlines()] if p.suffix=='.jsonl' else json.loads(data)
 guard(value);files[key]=dict(sha256=h,text=data.decode('utf-8'))
print(json.dumps(dict(files=files)))
'''


def allowed(name):
    p=Path(name)
    if '..' in p.parts or p.is_absolute():return False
    if name in ('state.json','launch-receipt.json','dev-gate-baseline.json','evaluation-population.json'):return True
    if len(p.parts)==2 and p.parts[0] in ('A','B'):
        return p.name in ('initialization.json','decisions.json','selected.json','adapter-parity.json','finished.json') or (p.name.startswith('epoch-') and p.name.endswith('-reload.json'))
    return len(p.parts)==2 and p.parts[0]=='results' and (p.suffix in ('.json','.jsonl'))


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8');tmp.replace(path)


def render():
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    state=read(PUBLIC/'state.json') if (PUBLIC/'state.json').exists() else dict(state='launch_pending')
    text=['# Ettin mixed-example A/B results','',f'Run state: {state["state"]}. Stage: {state.get("stage","pending")}.',
        'User authorized A and B only, after both Gemma 200-word-window comparisons. Cutoff stays 0.5. Localization is stopped pending user review. Text, checkpoints and optimizer states remain private.', '',
        'A uses 4,056 passages; B uses 7,373. Both start from the same pinned pretrained Ettin/head initialization. Every admitted training unit is visited each epoch, with equal human/AI loss weight. Three epochs per arm; select using development only.', '',
        '**Training/task clarification:** both A and B train binary heads on pure-labelled passages. B adds isolated AI continuations, preceding passages and infills generated with human context. Neither arm trains on the assembled human+AI documents; those are evaluation inputs. Actual mixed-window/token-boundary training is C and has not run. Retained earlier checkpoints are experimental references, not an established product baseline.', '',
        '## Epoch selection','', '| Arm | Epoch | Human dev flags / supported | Mixed human-character spill | Macro AI recall | Passes human-error gate |','| --- | ---: | ---: | ---: | ---: | --- |']
    for arm in ('A','B'):
        path=PUBLIC/arm/'decisions.json'
        if not path.exists():continue
        for r in read(path):
            h=r['human'];m=r['mixed'];text.append(f'| {arm} | {r["epoch"]} | {h["human_false_flags"]}/{h["human_documents"]} | {(m["human_character_false_highlight_fraction"] or 0):.2%} | {r["macro_ai_recall"]:.2%} | {r["eligible"]} |')
    for arm in ('A','B'):
        path=PUBLIC/'results'/f'diagnostic-{arm}-metrics.json'
        if not path.exists():continue
        r=read(path);text+=['',f'## Arm {arm}: opened diagnostic evaluation','',f'Exact checkpoint version: {r["model_id"]}. These tests were previously inspected and are diagnostic, not fresh blind confirmation. Unresolved copying cases stay separately labelled.', '',
            '| Panel | Human flags / humans | AI detected / supported AI | Unsupported | Human-character false highlights |','| --- | ---: | ---: | ---: | ---: |']
        for f in r['facets']:
            if f['fields']==['panel']:text.append(f'| {f["values"][0]} | {f["human_false_flags"]}/{f["human_documents"]} | {f["ai_detected"]}/{f["ai_documents"]} | {f["unsupported"]} | {(f["human_character_false_highlight_fraction"] or 0):.2%} |')
        text+=['','| Panel | Exact generator ID | Genre | AI detected / supported |','| --- | --- | --- | ---: |']
        for f in r['facets']:
            if f['fields']==['panel','generator','genre'] and f['values'][1]!='None':text.append('| '+' | '.join(f['values'])+f' | {f["ai_detected"]}/{f["ai_documents"]} |')
        text+=['','| Genre | Human false flags / human controls |','| --- | ---: |']
        for f in r['facets']:
            if f['fields']==['genre']:text.append(f'| {f["values"][0]} | {f["human_false_flags"]}/{f["human_documents"]} |')
        text+=['','Group bootstrap intervals, source/brief group counts, copying-status slices, actual length conditions and complete metadata error/prediction IDs are in the adjacent metrics/JSONL files. Zero observed flags do not establish a zero population false-positive rate.','']
    text+=['','All checkpoints remain experimental. The gate failed at fixed 0.5; no threshold is retuned or checkpoint promoted by this report. Localization has not started. A fixed numeric cutoff is not a matched human false-positive operating point across differently trained models.','']
    tmp=PUBLIC/'REPORT.md.tmp';tmp.write_text('\n'.join(text),encoding='utf-8');tmp.replace(PUBLIC/'REPORT.md')


def collect():
    PUBLIC.mkdir(parents=True,exist_ok=True);known_path=PUBLIC/'download-hashes.json';known=json.loads(known_path.read_text(encoding='utf-8')) if known_path.exists() else {}
    command='python3 -c '+shlex.quote(EXPORTER)
    result=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=10','training-host',command],input=json.dumps(known).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    if result.returncode:
        PRIVATE.mkdir(parents=True,exist_ok=True);(PRIVATE/'collector-ssh-error.log').write_bytes(result.stderr);raise RuntimeError('Result collection failed; private SSH error retained')
    for name,item in json.loads(result.stdout)['files'].items():
        if not allowed(name):raise ValueError('Result path is not allowlisted')
        data=item['text'].encode('utf-8')
        if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Result transport changed')
        p=PUBLIC/name;p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_bytes(data);tmp.replace(p);known[name]=item['sha256']
    save(known_path,known);render()
    return json.loads((PUBLIC/'state.json').read_text(encoding='utf-8'))['state'] if (PUBLIC/'state.json').exists() else 'pending'


def commit():
    files=[p.relative_to(REPO_ROOT).as_posix() for p in PUBLIC.rglob('*') if p.is_file() and not p.name.endswith('.tmp')]
    subprocess.run(['git','add','--',*files],cwd=REPO_ROOT,check=True)
    if subprocess.run(['git','diff','--cached','--quiet','--',*files],cwd=REPO_ROOT).returncode:subprocess.run(['git','commit','--only','-m','Record Ettin A/B results before localization review','--',*files],cwd=REPO_ROOT,check=True)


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
