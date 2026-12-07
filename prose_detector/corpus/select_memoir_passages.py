"""Select memoir candidates using an explicit, reviewable work-level decision."""
import json
from collections import Counter
from prose_detector.common.storage import ROOT

# Classification is based on BNC title/author metadata and inspected source
# excerpts. This is not a claim that every selected passage was read manually.
WORKS={
 'ABU':'Personal political and ministerial recollections',
 'CDM':'First-person family and neighbourhood recollections',
 'CHE':'First-person account of childhood and keeping an owl',
 'B11':'First-person recollections of youth and travel',
 'B3F':'First-person recollections of wartime WAAF service',
 'H0A':'Explicitly titled autobiography with travel and personal recollections',
 'B1Y':'First-person family and adoption recollections',
 'BN3':'Explicitly titled memories; first-person childhood recollections',
 'J56':'Explicitly titled memoirs, narrated by the named author',
 'FPN':'First-person personal and professional recollections',
 'H9Y':'First-person personal anecdotes and reflective humour',
 'G3B':'First-person recollections of growing up in Fascist Italy',
 'B22':'First-person childhood and family memories',
 'CA9':'First-person family and childhood recollections',
 'B2E':'First-person recollections of wartime life',
 'AC6':'First-person personal and literary recollections',
 'AE8':'First-person travel recollections',
 'EVN':'First-person professional and social recollections',
 'CDC':'Explicitly titled personal memories and reflections',
 'A6E':'Coauthored first-person memoir; both credited authors remain grouped',
}

def main():
 rows=[json.loads(l) for l in (ROOT/'corpus/bnc/review-candidates.jsonl').read_text().splitlines()]
 selected=[]
 for row in rows:
  code=row['document_id'].split(':')[-1]
  if code not in WORKS:continue
  assert row['genre_provisional']=='biography_requires_genre_review'
  row['genre_provisional']='essays_reviews_memoir'
  row['subgenre']='memoir'
  row['genre_review']={'method':'Assistant work-level classification from supplied metadata and inspected excerpt; not exhaustive passage reading','reason':WORKS[code]}
  selected.append(row)
 counts=Counter(r['document_id'] for r in selected)
 assert len(selected)==100 and len(counts)==20 and max(counts.values())==5,counts
 out=ROOT/'corpus/bnc/memoir-review-candidates.jsonl'
 out.write_text(''.join(json.dumps(r)+'\n' for r in selected),encoding='utf-8')
 print(json.dumps({'selected':len(selected),'works':len(counts),'passage_review_pending':True}))

if __name__=='__main__':main()
