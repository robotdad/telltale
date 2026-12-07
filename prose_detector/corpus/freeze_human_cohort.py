"""Freeze reviewed humans and author-disjoint partitions before generation."""
from collections import Counter,defaultdict
import hashlib
import json
import re
from pathlib import Path
from prose_detector.corpus.build_corpus_v3 import sha
from prose_detector.generation.review_and_brief import candidates,VERSION
from prose_detector.common.storage import ROOT

def read_journal(path):
 return [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []

def assign_splits(rows,groups):
 components=defaultdict(list);assignments={}
 for row in rows:
  if row.get('required_split')=='source_holdout':assignments[row['passage_id']]='source_holdout'
  else:components[groups[row['passage_id']]].append(row)
 remaining=set(components)
 totals=Counter((r['source'],r['genre_provisional']) for rs in components.values() for r in rs)
 total=sum(totals.values())
 for split,target in [('calibration',300),('test',300),('development',150)]:
  selected=Counter();n=0
  while n<target:
   def priority(component):
    rs=components[component]
    benefit=sum(max(0,totals[(r['source'],r['genre_provisional'])]*target/total-selected[(r['source'],r['genre_provisional'])]) / max(1,totals[(r['source'],r['genre_provisional'])]*target/total) for r in rs)/len(rs)
    return (-benefit,abs(target-n-len(rs)),sha(component+split+'42'))
   chosen=min(remaining,key=priority);remaining.remove(chosen)
   for row in components[chosen]:
    assignments[row['passage_id']]=split;selected[(row['source'],row['genre_provisional'])]+=1;n+=1
 for component in remaining:
  for row in components[component]:assignments[row['passage_id']]='train'
 return assignments

def discourse_mode(row):
 if row['genre_provisional']=='fiction':
  # This sets discourse form, not author imitation or detector avoidance.
  text=row['text'];openings=text.count('\u2018')+text.count('\u201c')+text.count('"')//2
  return 'Dialogue between characters interspersed with narration' if openings>=4 else 'Primarily narrative fiction'
 if row.get('subgenre')=='memoir':return 'Personal recollection or memoir, preserving the perspective in the assignment'
 if row['genre_provisional']=='correspondence':return 'The continuous body of a letter, without greeting, address block or signature'
 return 'Continuous '+row['genre_provisional'].replace('_',' ')+' prose'

def main():
 root=ROOT/'experiments/substantive-v3';rows=candidates()
 audit=json.loads((root/'combined-integrity.json').read_text())
 assert audit['candidate_content_sha256']==sha(json.dumps(rows,sort_keys=True))
 assert audit['span_checks_passed'] and not any(audit[k] for k in ['cap_exceptions','structural_flags','near_duplicates'])
 assert len(rows)==2000 and audit['named_author_components']>=300
 groups=json.loads((root/'global-groups.json').read_text())
 judgments={r['passage_id']:r for r in read_journal(root/'passage-adjudications.jsonl')}
 editorial={r['passage_id']:r for r in read_journal(root/'editorial-review-pdr-memoir.jsonl')}
 editorial.update({r['passage_id']:r for r in read_journal(root/'editorial-review-fiction.jsonl')})
 reviews={r['passage_id']:r for r in read_journal(root/'review-brief-journal-v2.jsonl')}
 pending=[];prepared=[]
 for row in rows:
  rid=row['passage_id'];review=reviews.get(rid)
  if not review or review['text_sha256']!=hashlib.sha256(row['text'].encode()).hexdigest() or review['prompt_version']!=VERSION:
   pending.append({'id':rid,'reason':'missing current model-assisted review'});continue
  try:
   answer=json.loads(review['result']['text'])
   assert all(type(answer[k]) is bool for k in ['extraction_problem','mostly_quotation','genre_mismatch'])
   assert 20<=len(answer['brief'].split())<=150 and review['result']['finish']=='stop'
  except (ValueError,KeyError,TypeError,AssertionError):
   pending.append({'id':rid,'reason':'invalid brief or structural review'});continue
  flags=[k for k in ['extraction_problem','mostly_quotation','genre_mismatch'] if answer[k]]
  decision=judgments.get(rid) or editorial.get(rid)
  if flags and (not decision or decision.get('accepted') is not True):
   pending.append({'id':rid,'reason':'unresolved model-assisted flags','flags':flags});continue
  if decision and decision.get('accepted') is not True:
   pending.append({'id':rid,'reason':'editorial rejection or uncertainty'});continue
  if decision and decision.get('text_sha256')!=hashlib.sha256(row['text'].encode()).hexdigest():
   pending.append({'id':rid,'reason':'editorial text hash missing or changed'});continue
  prepared.append({**row,'id':rid,'label':0,'genre':row['genre_provisional'],
   'brief':answer['brief'],'evaluation_cluster':groups[rid],
   'discourse_mode':discourse_mode(row),
   'leakage_groups':['component:'+groups[rid]],
   'review':{'accepted':True,'method':'Source provenance and reconstruction checks; local model-assisted structural screen; assistant adjudication of flags. Not exhaustive manual reading of all unflagged passages.',
     'brief_length_policy':'20-150 words; this is a content sketch, not a guarantee of semantic fidelity',
     'model_flags':flags,'adjudication':decision}})
 if pending:
  (root/'human-freeze-blockers.json').write_text(json.dumps(pending,indent=2))
  raise RuntimeError(f'{len(pending)} unresolved passage reviews; see human-freeze-blockers.json')
 splits=assign_splits(rows,groups)
 for row in prepared:row['split']=splits[row['id']]
 out=root/'frozen';out.mkdir(exist_ok=False)
 body=''.join(json.dumps(r)+'\n' for r in prepared).encode()
 (out/'humans.jsonl').write_bytes(body)
 manifest={'human_cohort_frozen':True,'ready_for_training':False,'rows_file':'humans.jsonl',
  'rows_sha256':hashlib.sha256(body).hexdigest(),'held_out_generator_families':['granite'],
  'human_count':len(prepared),'split_counts':dict(Counter(r['split'] for r in prepared)),
  'genre_counts':dict(Counter(r['genre'] for r in prepared)),
  'source_holdout':'All ICIC letters; writer identities unresolved, so no individual author count claimed',
  'generation_review_pending':True,'integrity_receipt_sha256':hashlib.sha256((root/'combined-integrity.json').read_bytes()).hexdigest()}
 (out/'human-manifest.json').write_text(json.dumps(manifest,indent=2))
 print(json.dumps(manifest,indent=2))

if __name__=='__main__':main()
