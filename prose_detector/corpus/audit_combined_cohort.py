"""Independent reconstruction, global author grouping and duplicate screening."""
from prose_detector.common.paths import CONFIG_DIR
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from prose_detector.corpus.build_corpus_v3 import Groups,sha,norm
from prose_detector.common.passage_boundaries import span_starts_after_boundary,sentence_end
from prose_detector.generation.review_and_brief import candidates
from prose_detector.common.storage import ROOT
from prose_detector.common.author_identity import key as full_author_key,link_names

def author_key(name):
 return full_author_key(name)

def main():
 rows=candidates();groups=Groups();source_cache={};extractions={};flags=[];bnc_cache={};bnc_used=defaultdict(set)
 bnc_archive=zipfile.ZipFile(ROOT/'corpus/bnc/2554.zip')
 aliases=json.loads((CONFIG_DIR / 'author_aliases.json').read_text(encoding='utf-8'))
 link_names(groups,[a['name'] if isinstance(a,dict) else a for row in rows for a in row['authors']])
 for alias in aliases:
  for name in alias['names']:groups.union('author:'+author_key(alias['names'][0]),'author:'+author_key(name))
 for row in rows:
  rid='passage:'+row['passage_id'];groups.find(rid)
  names=[a['name'] if isinstance(a,dict) else a for a in row['authors']]
  for name in names:groups.union(rid,'author:'+author_key(name))
  groups.union(rid,'work:'+row.get('work_id',row['document_id']))
  if row.get('author_component'):groups.union(rid,row['source']+':component:'+row['author_component'])
  if row.get('required_split')=='source_holdout':groups.union(rid,'source:OANC-ICIC')
  text=row['text'];assert 150<=len(text.split())<=300
  assert sha(norm(text))==row['normalized_sha256']
  if row['source']=='BNC':
   member=row['archive_member']
   if member not in bnc_cache:
    raw=bnc_archive.read(member);root=ET.fromstring(raw).find('wtext')
    sentences=[(s.get('n'),' '.join(''.join(s.itertext()).split())) for s in root.iter('s')]
    bnc_cache[member]=(hashlib.sha256(raw).hexdigest(),sentences,{k:i for i,(k,t) in enumerate(sentences)})
   digest,sentences,positions=bnc_cache[member]
   assert digest==row['source_sha256']
   first,last=[positions[s] for s in row['sentence_ids_inclusive']]
   assert ' '.join(t for _,t in sentences[first:last+1])==text
   span=set(range(first,last+1));assert not span&bnc_used[member];bnc_used[member].update(span)
   continue
  path=row['source_path']
  if path not in source_cache:
   raw=Path(path).read_bytes();source_cache[path]=(hashlib.sha256(raw).hexdigest(),raw)
  digest,raw=source_cache[path];assert digest==row['source_sha256']
  if row['source']=='PDR':
   extraction_path=row['extraction_file']
   if extraction_path not in extractions:extractions[extraction_path]=json.loads(Path(extraction_path).read_text(encoding='utf-8'))
   extraction=extractions[extraction_path];ps={p['paragraph_id']:p for p in extraction['paragraphs']}
   paragraphs=[ps[p] for p in row['segment_paragraph_ids']]
   from prose_detector.corpus.select_pdr_passages import gap_safe
   for a,b in zip(paragraphs,paragraphs[1:]):assert gap_safe(raw[a['raw_byte_end']:b['raw_byte_start']].decode(extraction['charset']))
   source=' '.join(p['text'] for p in paragraphs);start,end=row['segment_text_offsets']
   original=row.get('raw_extracted_text',text)
   assert source[start:end]==original and span_starts_after_boundary(source,start)
   if row.get('repair_version'):
    from prose_detector.corpus.repair_pdr_citations import repair
    reconstructed=repair({**row,'passage_id':row['supersedes_passage_id'],'text':original})
    assert reconstructed['text']==text and reconstructed['citation_deletions']==row['citation_deletions']
   review=json.loads(Path(row['source_review_file']).read_text(encoding='utf-8'));assert review['accepted_for_prose_sampling']
  else:
   source=raw.decode('utf-8-sig');start,end=row['source_offsets_decoded_chars']
   assert source[start:end]==row['raw_text'] and ' '.join(row['raw_text'].split())==text
   assert span_starts_after_boundary(source,start)
  if not sentence_end(text.split()[-1]):flags.append({'id':row['passage_id'],'reason':'nonterminal ending'})
 bnc_archive.close()
 # Global groups deliberately merge initial/full-name ambiguities, as well
 # as documented aliases and source author IDs. This may overgroup names.
 component_rows=defaultdict(list)
 for row in rows:component_rows[groups.find('passage:'+row['passage_id'])].append(row)
 cap_exceptions=[{'ids':[r['passage_id'] for r in rs],'authors':[r['authors'] for r in rs],'count':len(rs)} for rs in component_rows.values() if len(rs)>5 and rs[0]['source']!='OANC-ICIC']
 shingles=[];inverted=defaultdict(list);pairs=Counter()
 for index,row in enumerate(rows):
  tokens=re.findall(r'\w+',norm(row['text']));s={' '.join(tokens[i:i+5]) for i in range(len(tokens)-4)};shingles.append(s)
  for shingle in s:
   for other in inverted[shingle]:pairs[(other,index)]+=1
   inverted[shingle].append(index)
 duplicates=[]
 for (a,b),count in pairs.items():
  ratio=count/min(len(shingles[a]),len(shingles[b]))
  if ratio>=.8:duplicates.append({'ids':[rows[a]['passage_id'],rows[b]['passage_id']],'shared_fraction':ratio})
 receipt={'passages':len(rows),'candidate_content_sha256':sha(json.dumps(rows,sort_keys=True)), 'genres':dict(Counter(r['genre_provisional'] for r in rows)),
  'named_author_components':sum(bool(rs[0]['authors']) for rs in component_rows.values()),
  'author_grouping_policy':'Source author IDs/components, documented pseudonyms, exact normalized names, compatible initial/full-name and first-name-prefix variants; distinct full first names retained separately. Not exhaustive biographical identity verification',
  'cap_exceptions':cap_exceptions,'structural_flags':flags,'near_duplicates':duplicates,
  'span_checks_passed':True,'labels_approved':False}
 out=ROOT/'experiments/substantive-v3'
 (out/'combined-integrity.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 (out/'global-groups.json').write_text(json.dumps({r['passage_id']:sha(groups.find('passage:'+r['passage_id']))[:24] for r in rows},indent=2))
 print(json.dumps({k:v for k,v in receipt.items() if k!='cap_exceptions'},indent=2))
 print('Author cap exceptions:',len(cap_exceptions))

if __name__=='__main__':main()
