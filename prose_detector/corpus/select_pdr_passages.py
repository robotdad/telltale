"""Select source-traceable contemporary prose without bridging omitted material."""
from collections import Counter
import hashlib
import html
import json
from pathlib import Path
import re
from prose_detector.corpus.build_corpus_v3 import sha,norm
from prose_detector.common.passage_boundaries import sentence_end
from prose_detector.common.storage import ROOT

def gap_safe(raw):
 if re.search(r'<(?:blockquote|figure|figcaption|img|h[1-6]|hr|ul|ol|table)\b',raw,re.I):return False
 return not html.unescape(re.sub(r'<[^>]*>','',raw)).strip()

def quoted_words(text):
 spans=re.findall(r'“([^”]+)”|‘([^’]+)’|"([^"\n]+)"',text)
 counts=[len(next(s for s in span if s).split()) for span in spans if any(span)]
 return max(counts,default=0),sum(counts)

def main():
 root=ROOT/'corpus/pdr-historical'
 reviews=[json.loads(l) for l in (root/'source-review.jsonl').read_text(encoding='utf-8').splitlines()]
 pool=[];rejected=Counter()
 for review in reviews:
  if not review['accepted_for_prose_sampling']:continue
  path=Path(review['extraction_file']); data=json.loads(path.read_text(encoding='utf-8'))
  raw=(path.parent/'snapshot.html').read_bytes()
  assert hashlib.sha256(raw).hexdigest()==review['source_sha256']
  segments=[]
  for paragraph in data['paragraphs']:
   assert raw[paragraph['raw_byte_start']:paragraph['raw_byte_end']].decode(data['charset'])==paragraph['html']
   if not segments or not gap_safe(raw[segments[-1][-1]['raw_byte_end']:paragraph['raw_byte_start']].decode(data['charset'])):
    segments.append([])
   segments[-1].append(paragraph)
  for segment_index,segment in enumerate(segments):
   text=' '.join(p['text'] for p in segment);words=list(re.finditer(r'\S+',text))
   for begin in range(max(0,len(words)-149)):
    if begin and not sentence_end(words[begin-1].group()):continue
    end=min(begin+180,len(words))
    while end<len(words) and end-begin<280 and not sentence_end(words[end-1].group()):end+=1
    if not 150<=end-begin<=280 or not sentence_end(words[end-1].group()):continue
    startchar=words[begin].start();endchar=words[end-1].end();passage=text[startchar:endchar]
    maximum,total=quoted_words(passage)
    if maximum>20 or total>30:
     rejected['substantial inline quotation']+=1;continue
    if re.search(r'\ufffd|https?://|\[\d+\]|\bcopyright\b',passage,re.I):
     rejected['artifact or rights notice']+=1;continue
    discovery=data['discovery'];authors=discovery['authors']
    pool.append({'passage_id':'pdr-'+sha(discovery['url']+str(segment_index)+str(startchar))[:20],
     'document_id':discovery['url'],'work_id':discovery['url'],'source':'PDR','publication':'Public Domain Review',
     'authors':authors,'genre_provisional':'essays_reviews_memoir','subgenre':'historical and cultural essay',
     'text':passage,'normalized_sha256':sha(norm(passage)),'source_sha256':review['source_sha256'],
     'source_path':str(path.parent/'snapshot.html'),'extraction_file':str(path),
     'segment_paragraph_ids':[p['paragraph_id'] for p in segment],'segment_text_offsets':[startchar,endchar],
     'source_review_file':str(path.parent/'source-review.json'),'date_evidence':review['date_evidence'],
     'actual_capture_timestamp':review['actual_capture_timestamp'],'rights_evidence':review['license'],
     'transformation':'Sentence-aligned span of adjacent extracted paragraphs; no gap containing omitted text or structural blocks bridged',
     'inline_quote_words':total,'audit_status':'pending passage review','label':None,'split':None})
 counts=Counter();selected=[];seen=set();intervals={}
 (root/'candidate-pool.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in pool),encoding='utf-8')
 for row in sorted(pool,key=lambda r:sha(r['passage_id']+'pdr-v3')):
  if len(selected)==400:break
  authors=[norm(a) for a in row['authors']]
  if any(counts[a]>=5 for a in authors) or row['normalized_sha256'] in seen:continue
  key=(row['document_id'],tuple(row['segment_paragraph_ids']));start,end=row['segment_text_offsets']
  if any(max(start,a)<min(end,b) for a,b in intervals.get(key,[])):continue
  selected.append(row);seen.add(row['normalized_sha256']);counts.update(authors);intervals.setdefault(key,[]).append((start,end))
 out=root/'review-candidates.jsonl'
 out.write_text(''.join(json.dumps(r)+'\n' for r in selected),encoding='utf-8')
 summary={'selected':len(selected),'target':400,'authors':len(counts),'works':len({r['document_id'] for r in selected}),'candidate_windows':len(pool),'rejected':dict(rejected),'labels_approved':False}
 (root/'selection-summary.json').write_text(json.dumps(summary,indent=2))
 print(json.dumps(summary,indent=2))
 if len(selected)!=400:raise RuntimeError('Insufficient clean essay coverage')

if __name__=='__main__':main()
