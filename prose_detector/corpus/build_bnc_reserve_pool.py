"""Recover alternative nonoverlapping windows from already classified BNC works."""
from collections import defaultdict
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from prose_detector.corpus.build_corpus_v3 import norm,sha
from prose_detector.corpus.select_bnc_passages import segments
from prose_detector.common.storage import ROOT

def main():
 folder=ROOT/'corpus/bnc'
 base=[json.loads(l) for l in (folder/'review-candidates.jsonl').read_text().splitlines()]
 base=[r for r in base if 'biography' not in r['genre_provisional']]
 base += [json.loads(l) for l in (folder/'memoir-review-candidates.jsonl').read_text().splitlines()]
 if (folder/'expanded-review-candidates.jsonl').exists():
  base += [r for r in map(json.loads,(folder/'expanded-review-candidates.jsonl').read_text().splitlines()) if 'biography' not in r['genre_provisional']]
 templates={r['archive_member']:r for r in base};pool=[]
 with zipfile.ZipFile(folder/'2554.zip') as archive:
  for member,template in templates.items():
   raw=archive.read(member);assert hashlib.sha256(raw).hexdigest()==template['source_sha256']
   for segment in segments(ET.fromstring(raw).find('wtext')):
    offset=0
    while offset<len(segment):
     end=offset;words=0
     while end<len(segment) and words<180:words+=len(segment[end][1].split());end+=1
     if 150<=words<=300:
      first,last=segment[offset][0],segment[end-1][0];text=' '.join(s[1] for s in segment[offset:end])
      pool.append({**template,'passage_id':'bnc-'+sha(template['document_id']+str(first))[:20],
       'sentence_ids_inclusive':[first,last],'text':text,'normalized_sha256':sha(norm(text)),
       'audit_status':'Alternative source window requires independent passage review'})
     offset=end
 (folder/'reserve-pool.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in pool),encoding='utf-8')
 print(json.dumps({'reserve_candidates':len(pool),'works':len(templates)}))

if __name__=='__main__':main()
