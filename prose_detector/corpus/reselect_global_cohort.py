"""Preserve genre/source quotas while enforcing cross-source author caps."""
from prose_detector.common.paths import CONFIG_DIR
from collections import Counter,defaultdict
import json
from pathlib import Path
from prose_detector.corpus.build_corpus_v3 import Groups,sha
from prose_detector.common.author_identity import key,link_names
from prose_detector.common.passage_boundaries import sentence_end,span_starts_after_boundary
from prose_detector.common.storage import ROOT

def read(relative):return [json.loads(l) for l in (ROOT/relative).read_text(encoding='utf-8').splitlines()]

def main():
 bnc=[r for r in read('corpus/bnc/review-candidates.jsonl') if 'biography' not in r['genre_provisional']]+read('corpus/bnc/memoir-review-candidates.jsonl')
 bnc += read('corpus/bnc/reserve-pool.jsonl')
 icic=read('corpus/oanc/icic-review-candidates.jsonl')
 pdr=read('corpus/pdr-historical/review-candidates.jsonl')+read('corpus/pdr-historical/candidate-pool.jsonl')
 repair_path=ROOT/'corpus/pdr-historical/citation-repaired-candidates.jsonl'
 if repair_path.exists():pdr=[json.loads(l) for l in repair_path.read_text(encoding='utf-8').splitlines()]+pdr
 oanc=read('corpus/substantive-v3-boundary-reviewed/review-manifest.jsonl')+read('corpus/substantive-v3-boundary-reviewed/candidate-pool.jsonl')
 allrows={r['passage_id']:r for r in bnc+icic+pdr+oanc}
 decisions=[]
 for name in ['passage-adjudications.jsonl','editorial-review-pdr-memoir.jsonl','editorial-review-fiction.jsonl']:
  path=ROOT/'experiments/substantive-v3'/name
  if path.exists():decisions.extend(json.loads(l) for l in path.read_text(encoding='utf-8').splitlines())
 rejected_ids={r['passage_id'] for r in decisions if r['accepted'] is False}
 rejected_docs={r['document_id'] for r in decisions if r['accepted'] is False and r.get('scope')=='document'}
 rejected_intervals=defaultdict(list)
 def interval(row):
  if row['source']=='PDR':return (row['document_id'],tuple(row['segment_paragraph_ids'])),row['segment_text_offsets']
  if row['source']=='BNC':
   a,b=map(int,row['sentence_ids_inclusive']);return (row['document_id'],),(a,b+1)
  return (row['document_id'],),row['source_offsets_decoded_chars']
 for rid in rejected_ids:
  if rid in allrows:
   segment,span=interval(allrows[rid]);rejected_intervals[segment].append((*span,rid))
 consumed=[]
 for relative in ['contemporary-v1/human-manifest.json','generalization-v2/frozen-manifest.json']:
  consumed.extend(json.loads((ROOT/'experiments'/relative).read_text(encoding='utf-8')))
 blocked_names={a for r in consumed for a in r['author_ids']}
 groups=Groups();names=[]
 for row in allrows.values():
  rid='passage:'+row['passage_id'];groups.find(rid)
  for author in row['authors']:
   name=author['name'] if isinstance(author,dict) else author;names.append(name)
   groups.union(rid,'author:'+key(name))
  groups.union(rid,'work:'+row.get('work_id',row['document_id']))
  if row.get('author_component'):groups.union(rid,row['source']+':component:'+row['author_component'])
 link_names(groups,set(names)|blocked_names)
 for alias in json.loads((CONFIG_DIR / 'author_aliases.json').read_text()):
  for name in alias['names']:groups.union('author:'+key(alias['names'][0]),'author:'+key(name))
 blocked_components={groups.find('author:'+key(name)) for name in blocked_names}
 counts=Counter();quotas=Counter();selected=[];ids=set();hashes=set();intervals=defaultdict(list);rejected=Counter();source_texts={}
 limits={'BNC/fiction':700,'BNC/expository':145,'BNC/correspondence':5,'BNC/essays_reviews_memoir':100,'PDR':400,'OANC/Slate':400,'OANC/technical':150,'OANC/OUP':5,'ICIC':95}
 for row in bnc+icic+pdr+oanc:
  rid=row['passage_id'];component=groups.find('passage:'+rid)
  quota='BNC/'+row['genre_provisional'] if row['source']=='BNC' else 'PDR' if row['source']=='PDR' else 'ICIC' if row['source']=='OANC-ICIC' else row['publication']
  if quota not in limits or quotas[quota]>=limits[quota] or rid in ids:continue
  if rid in rejected_ids or row['document_id'] in rejected_docs:rejected['editorial exclusion']+=1;continue
  segment,(start,end)=interval(row)
  if any(max(start,a)<min(end,b) and old!=row.get('supersedes_passage_id') for a,b,old in rejected_intervals[segment]):rejected['overlaps rejected passage']+=1;continue
  if component in blocked_components:rejected['prior experiment author component']+=1;continue
  if row['authors'] and counts[component]>=5:rejected['global author cap']+=1;continue
  if row['normalized_sha256'] in hashes:continue
  if row['source']!='BNC' and not sentence_end(row['text'].split()[-1]):rejected['nonterminal/signoff ending']+=1;continue
  if row['source'] in {'OANC','OANC-ICIC'}:
   path=row['source_path']
   if path not in source_texts:source_texts[path]=Path(path).read_bytes().decode('utf-8-sig')
   if not span_starts_after_boundary(source_texts[path],row['source_offsets_decoded_chars'][0]):
    rejected['abbreviation mistaken for sentence boundary']+=1;continue
  if segment and any(max(start,a)<min(end,b) for a,b in intervals[segment]):continue
  if segment:intervals[segment].append((start,end))
  ids.add(rid);hashes.add(row['normalized_sha256']);counts[component]+=1;quotas[quota]+=1;selected.append(row)
 summary={'selected':len(selected),'quotas':dict(quotas),'targets':limits,'rejected':dict(rejected),'genres':dict(Counter(r['genre_provisional'] for r in selected))}
 print(json.dumps(summary,indent=2))
 assert dict(quotas)==limits,summary
 out=ROOT/'experiments/substantive-v3'
 previous=out/'reselected-human-candidates.jsonl'
 if previous.exists():
  body=previous.read_text(encoding='utf-8')
  archive=out/('human-candidates-reselection-'+sha(body)[:16]+'.jsonl')
  if not archive.exists():archive.write_text(body,encoding='utf-8')
 (out/'reselected-human-candidates.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in sorted(selected,key=lambda r:r['passage_id'])),encoding='utf-8')
 (out/'reselection-summary.json').write_text(json.dumps(summary,indent=2))

if __name__=='__main__':main()
