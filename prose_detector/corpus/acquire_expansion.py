"""Bounded, resumable source discovery/intake; never assigns training approval.

Uses the catalog/metadata endpoints and provenance approach of timecapsule-data.
No historical vocabulary filters or LLM text correction. Originals stay immutable.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from prose_detector.common.storage import ROOT, check, usage

OUT = ROOT / 'corpus/expansion-v1'
CAP = 200 * 1024**2

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')

def fetch(url, path, limit=8*1024**2):
    host=urllib.parse.urlsplit(url).hostname or ''
    if host=='archive.org' or host.endswith('.archive.org'):
        raise RuntimeError('Internet Archive acquisition disabled by user; use clean digital/transcribed sources')
    if path.exists():
        return path.read_bytes()
    if usage(OUT) + limit > CAP:
        raise RuntimeError('Expansion intake cap reached')
    # Full study/corpus accounting occurs at startup. All writes in this tool
    # share the bounded OUT directory, so avoid rescanning installed packages
    # and model caches before every small HTTP request.
    if shutil.disk_usage(OUT).free-limit < 200*1024**3:
        raise RuntimeError('Free-space reserve reached')
    req = urllib.request.Request(url, headers={'User-Agent':'ProseResearch/0.1 bounded source audit'})
    time.sleep(0.5)
    with urllib.request.urlopen(req, timeout=40) as response:
        raw = response.read(limit+1)
        if len(raw)>limit: raise ValueError('Per-file download cap exceeded')
        receipt = {'requested_url':url,'resolved_url':response.url,
                   'retrieved_utc':datetime.now(timezone.utc).isoformat(),
                   'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    save(path.with_name(path.name+'.receipt.json'),receipt)
    return raw

def discover():
    raw=fetch('https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv',OUT/'discovery/pg_catalog.csv',40*1024**2)
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    selected=[]; authors=set()
    for r in reversed(rows):
        if r.get('Language')!='en': continue
        author='; '.join(a.strip() for a in r.get('Authors','').split(';') if '[' not in a)
        dates=re.findall(r'\b(\d{4})\s*-',author)
        if not dates or not any(1890<=int(d)<=1950 for d in dates): continue
        if not re.search(r'fiction|short stories',r.get('Subjects',''),re.I): continue
        if author in authors: continue
        authors.add(author)
        selected.append({'source':'gutenberg','id':r['Text#'],'title':r['Title'],
                         'author':author,'catalog':r,'genre_candidate':'fiction',
                         'date_status':'original publication unverified; author dates only',
                         'training_ready':False})
        if len(selected)>=60: break
    save(OUT/'discovery/gutenberg-candidates.json',selected)
    queries={
      'essays_memoir':'(subject:essays OR subject:memoirs OR subject:autobiography)',
      'correspondence':'(subject:correspondence OR subject:diaries OR title:letters OR title:diary)',
      'journalism':'(subject:journalism OR subject:reportage OR title:reportage)',
    }
    for genre,term in queries.items():
        q='mediatype:texts AND language:eng AND date:[1945-01-01T00:00:00Z TO 2021-12-31T23:59:59Z] AND licenseurl:* AND '+term+' AND NOT collection:inlibrary'
        url='https://archive.org/advancedsearch.php?'+urllib.parse.urlencode(
          {'q':q,'output':'json','rows':100,'sort[]':'downloads desc',
           'fl[]':['identifier','title','creator','date','licenseurl','description','subject','collection']},doseq=True)
        data=json.loads(fetch(url,OUT/f'discovery/ia-{genre}.json'))
        print(genre,data['response']['numFound'],'catalog matches',flush=True)
    print('Gutenberg',len(selected),'distinct author candidates',flush=True)

def get_pg(limit):
    result=[]
    for r in json.loads((OUT/'discovery/gutenberg-candidates.json').read_text(encoding='utf8'))[:limit]:
        row=dict(r); ident=r['id']; path=OUT/f'raw/pg-{ident}.txt'
        try:
            raw=fetch(f'https://www.gutenberg.org/ebooks/{ident}.txt.utf-8',path)
            text=raw.decode('utf-8-sig')
            begin=re.search(r'\*\*\* START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*',text,re.I)
            end=re.search(r'\*\*\* END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK',text,re.I)
            if not begin or not end or end.start()<=begin.end(): raise ValueError('Missing Gutenberg boundaries')
            body=text[begin.end():end.start()]
            evidence=re.findall(r'[^\n]*(?:first published|originally published|published in|produced from|copyright)[^\n]*(?:\n[^\n]*){0,2}',body,re.I)
            row.update(raw_path=str(path),raw_sha256=hashlib.sha256(raw).hexdigest(),
              body_start=begin.end(),body_end=end.start(),word_count=len(body.split()),
              date_evidence=evidence[:12],status='downloaded_pending_source_review',
              rights_basis='Project Gutenberg item license; retain embedded license',
              transcription='Gutenberg transcription; source scan not yet checked')
            (OUT/f'raw/pg-{ident}.body.txt').write_text(body,encoding='utf8')
        except Exception as exc: row.update(status='acquisition_failed',error=str(exc))
        result.append(row)
        save(OUT/'pg-intake.json',result)
        print('PG',ident,row['status'],row.get('word_count'),flush=True)

def get_ia(selection):
    raise RuntimeError('Internet Archive excluded by user; retained originals are archival only')
    selected=json.loads(Path(selection).read_text(encoding='utf8'))
    results=[]
    for row in selected:
        row=dict(row); ident=row['identifier']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',ident): raise ValueError('Invalid IA identifier')
        try:
            raw=fetch(f'https://archive.org/metadata/{ident}',OUT/f'metadata/ia-{ident}.json')
            meta=json.loads(raw); m=meta.get('metadata',{})
            row.update(metadata=m,training_ready=False)
            if str(m.get('access-restricted-item','')).lower()=='true': raise ValueError('Restricted item')
            files=[f for f in meta.get('files',[]) if f['name'].endswith('_djvu.txt') and not f.get('private') and int(f.get('size',0))<=8*1024**2]
            if not files: raise ValueError('No public bounded OCR text derivative')
            f=files[0]; path=OUT/f'raw/ia-{ident}.txt'
            data=fetch('https://archive.org/download/'+ident+'/'+urllib.parse.quote(f['name']),path)
            text=data.decode('utf-8-sig')
            row.update(status='downloaded_pending_source_review',raw_path=str(path),
              raw_sha256=hashlib.sha256(data).hexdigest(),word_count=len(text.split()),
              derivative=f,transcription='OCR; not corrected',
              date_status='catalog date only; source pages and original publication need verification',
              rights_status='uploader license assertion; source evidence review pending')
        except Exception as exc: row.update(status='acquisition_failed',error=str(exc))
        results.append(row); save(OUT/'ia-intake.json',results)
        print('IA',ident,row['status'],row.get('word_count'),flush=True)

def get_author():
    page='https://craphound.com/littlebrother/download/'
    fetch(page,OUT/'metadata/doctorow-little-brother.html')
    url='https://craphound.com/littlebrother/Cory_Doctorow_-_Little_Brother.txt'
    path=OUT/'raw/doctorow-little-brother.txt'
    raw=fetch(url,path)
    save(OUT/'author-intake.json',[{'source':'author_hosted','id':'doctorow-little-brother',
      'title':'Little Brother','author':'Cory Doctorow','genre_candidate':'fiction',
      'publication_year':2008,'publication_evidence_url':page,
      'rights_basis':'CC BY-NC-SA 3.0 explicitly stated by author and in text',
      'raw_path':str(path),'raw_sha256':hashlib.sha256(raw).hexdigest(),
      'word_count':len(raw.decode('utf8').split()),'training_ready':False,
      'status':'downloaded_pending_source_review',
      'notes':'Exclude introduction, afterwords and license; one author group shared with Content essays.'}])

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['discover','pg','ia','author']); p.add_argument('--limit',type=int,default=40); p.add_argument('--selection'); a=p.parse_args()
    check(CAP,category='corpus'); OUT.mkdir(parents=True,exist_ok=True)
    if a.action=='discover': discover()
    elif a.action=='pg': get_pg(a.limit)
    elif a.action=='ia': get_ia(a.selection)
    else: get_author()
