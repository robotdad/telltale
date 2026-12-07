"""Combine complete matched generations without relaxing human review gates."""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
from prose_detector.common.storage import ROOT
from prose_detector.training.train_study import normalized_window,load_manifest
from prose_detector.generation.generate_matched_study import load_assignments,PROTOCOL

def main():
 root=ROOT/'experiments/substantive-v3/frozen'
 manifest_path=root/'human-manifest.json';human_manifest=json.loads(manifest_path.read_text())
 raw=(root/human_manifest['rows_file']).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==human_manifest['rows_sha256'] and human_manifest['human_cohort_frozen']
 humans=load_assignments(root,[json.loads(l) for l in raw.decode().splitlines()]);rows=list(humans);failures=Counter();missing=[]
 generation={};manifest_sha=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
 for family in ['qwen','llama','granite']:
  path=root/'generation'/(family+'.jsonl')
  if not path.exists():raise ValueError('Missing generator journal: '+family)
  accepted={}
  for line in path.read_text(encoding='utf-8').splitlines():
   record=json.loads(line);assert record['human_manifest_sha256']==manifest_sha
   assert record['generation_protocol']==PROTOCOL
   if record['validation']['accepted_automatically']:accepted.setdefault(record['parent_id'],record)
   else:failures.update(family+':'+p for p in record['validation']['problems'])
  generation[family]=accepted
 for human in humans:
  families=['qwen','llama']+(['granite'] if human['split'] in {'test','source_holdout'} else [])
  for family in families:
   record=generation[family].get(human['id'])
   if not record:missing.append((human['id'],family));continue
   assert record['brief_sha256']==hashlib.sha256(human['brief'].encode()).hexdigest()
   rows.append({'id':human['id']+'::'+family,'parent_id':human['id'],'label':1,
    'text':record['result']['text'],'source':human['source'],'genre':human['genre'],
    'split':human['split'],'leakage_groups':human['leakage_groups'],'evaluation_cluster':human['evaluation_cluster'],
    'generator_family':family,'model_sha256':record['model_sha256'],'seed':record['result']['seed'],
    'review':{'accepted':True,'method':record['validation']['method'],'validation':record['validation']}})
 if missing:
  (root/'missing-generations.json').write_text(json.dumps(missing,indent=2));raise ValueError(f'{len(missing)} missing accepted counterparts')
 hashes=defaultdict(list)
 for row in rows:hashes[hashlib.sha256(normalized_window(row['text']).encode()).hexdigest()].append(row)
 cross_split_duplicates=[[r['id'] for r in rs] for rs in hashes.values() if len({r['split'] for r in rs})>1]
 if cross_split_duplicates:
  (root/'duplicate-generations.json').write_text(json.dumps(cross_split_duplicates,indent=2));raise ValueError('Identical normalized windows cross splits; regenerate before training')
 audit=json.loads((root/'generation-duplication-audit.json').read_text())
 assert audit['text_set_sha256']==hashlib.sha256(json.dumps(sorted((r['id'],r['text']) for r in rows),ensure_ascii=True).encode()).hexdigest()
 assert not audit['cross_split_near_duplicates'], 'Near-duplicate windows cross splits'
 # Review semantic fidelity independently before this final gate is opened.
 fidelity_path=root/'generation-comparability-review.json'
 if not fidelity_path.exists():raise ValueError('Generation topic/form comparability review has not been recorded')
 fidelity=json.loads(fidelity_path.read_text())
 assert fidelity['accepted'] is True and fidelity['human_manifest_sha256']==manifest_sha
 out=root/'training';out.mkdir(exist_ok=False)
 body=''.join(json.dumps(r)+'\n' for r in rows).encode();(out/'rows.jsonl').write_bytes(body)
 manifest={'ready_for_training':True,'rows_file':'rows.jsonl','rows_sha256':hashlib.sha256(body).hexdigest(),
  'held_out_generator_families':['granite'],'human_manifest_sha256':manifest_sha,
  'counts':dict(Counter(r['split']+':'+str(r['label']) for r in rows)),
  'generation_failure_counts':dict(failures),'comparability_review_sha256':hashlib.sha256(fidelity_path.read_bytes()).hexdigest()}
 manifest['generation_protocol']=PROTOCOL
 manifest['brief_source']='Content briefs within hash-verified frozen human rows; topic/form matching, not exact factual reconstruction'
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2));load_manifest(out/'manifest.json')
 print(json.dumps(manifest,indent=2))

if __name__=='__main__':main()
