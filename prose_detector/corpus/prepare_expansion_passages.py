"""Extract inspectable contiguous PG candidates; no model rewriting or approval."""
import hashlib
import json
import re
from pathlib import Path
from prose_detector.corpus.acquire_expansion import OUT, save

def main():
    rows=json.loads((OUT/'screened-manifest.json').read_text(encoding='utf8'))
    candidates=[]
    for row in rows:
        if row.get('date_screen')!='postwar_source_note':continue
        raw=Path(row['raw_path']).read_bytes();text=raw.decode('utf-8-sig')
        start=re.search(r'\*\*\* START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*',text,re.I)
        end=re.search(r'\*\*\* END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK',text,re.I)
        if not start or not end:continue
        lo=start.end();hi=end.start()
        note=re.search(r"\[Transcriber.s Note:[\s\S]*?\]",text[lo:hi],re.I)
        if note:lo+=note.end()
        paragraphs=list(re.finditer(r'\S[\s\S]*?(?=(?:\r?\n)[ \t]*(?:\r?\n)|\Z)',text[lo:hi]))
        first=next((p for p in paragraphs if len(p.group().split())>=30),None)
        if not first:continue
        a=lo+first.start();b=a
        for p in paragraphs:
            if lo+p.start()<a:continue
            b=lo+p.end()
            if len(text[a:b].split())>=1000:break
        passage=text[a:b]
        if len(passage.split())<750:continue
        candidates.append({'id':'expansion-pg-'+row['id'],'source_id':row['id'],
          'title':row['title'],'author_group_candidate':row['author'],
          'genre':'fiction','publication_years':row['source_note_years'],
          'raw_path':row['raw_path'],'raw_sha256':row['raw_sha256'],
          'decoded_text_start':a,'decoded_text_end':b,'text':passage,
          'word_count':len(passage.split()),'sha256':hashlib.sha256(passage.encode()).hexdigest(),
          'selection':'contiguous opening prose after source note; paragraph boundary >=1000 words',
          'source_scan_verified':False,'training_ready':False,
          'review_status':'mechanically extracted, requires passage review and cross-cohort deduplication',
          'split':None})
    with (OUT/'passage-candidates.jsonl').open('w',encoding='utf8') as f:
        for row in candidates:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    save(OUT/'passage-summary.json',{'candidates':len(candidates),
      'author_strings':len({r['author_group_candidate'] for r in candidates}),
      'min_words':min((r['word_count'] for r in candidates),default=0),
      'max_words':max((r['word_count'] for r in candidates),default=0),
      'training_ready':0})
    print((OUT/'passage-summary.json').read_text())

if __name__=='__main__':main()
