"""Bounded historical PDR acquisition. Outputs evidence, never approved labels.

Only the old WordPress entry-content layout is supported. Unknown layouts and
invalid primary-content encodings are quarantined rather than guessed.
"""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import html
from html.parser import HTMLParser
import json
import re
import threading
import urllib.parse
import urllib.request
from prose_detector.common.storage import ROOT, check

OUT = ROOT / 'corpus/pdr-historical'
LIMIT = 50 * 1024**2
LOCK = threading.Lock()

def fetch(url, maximum=2*1024**2):
    req = urllib.request.Request(url, headers={'User-Agent':'HistoricalProseResearch/0.1 (bounded academic corpus audit)'})
    with urllib.request.urlopen(req, timeout=50) as r:
        raw = r.read(maximum+1)
        if len(raw)>maximum:
            raise ValueError('response exceeds per-file limit')
        return raw, dict(r.headers), r.url

def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2),encoding='utf-8')

class Paragraphs(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source=source; self.lines=source.splitlines(keepends=True)
        self.stack=[]; self.current=None; self.rows=[]; self.stopped=False
    def pos(self):
        line,col=self.getpos()
        return sum(map(len,self.lines[:line-1]))+col
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        excluded=tag in {'blockquote','figure','figcaption','script','style','nav','aside','ul','ol','table'} or bool(re.search(r'caption|author.bio|social|swp_|footnote',attrs.get('class') or '',re.I))
        if excluded and self.current:
            self.current['excluded']=True
        if tag=='hr': self.stopped=True
        if tag=='p':
            self.current={'char_start':self.pos(),'parts':[],'excluded':self.stopped or any(x[1] for x in self.stack) or excluded}
        if tag not in {'img','br','hr','input','meta','link','wbr','source'}:
            self.stack.append((tag,excluded))
    def handle_endtag(self, tag):
        if tag=='p' and self.current:
            item=self.current; self.current=None
            end=self.source.find('>',self.pos())+1
            text=' '.join(''.join(item.pop('parts')).split())
            if text and not item.pop('excluded'):
                raw=self.source[item['char_start']:end]
                # Editorial standfirst, byline, captions, bio and license material.
                plain=re.sub(r'<[^>]+>','',raw)
                editorial=(not self.rows and bool(re.match(r'<p[^>]*>\s*<(?:strong|b)\b',raw,re.I)))
                bio=bool(re.search(r'^(?:This (?:article|essay)|Published |Creative Commons|The Public Domain Review)',text))
                if not editorial and not bio and len(text.split())>=20:
                    self.rows.append({**item,'char_end':end,'text':text,'word_count':len(text.split()),'html':raw})
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
    def handle_data(self,data):
        if self.current: self.current['parts'].append(data)

def extract(raw, headers):
    found=re.search(rb'<div\b[^>]*class=["\'][^"\']*\b(?:entry-content|storycontent)\b[^"\']*["\'][^>]*>',raw,re.I)
    if not found: raise ValueError('unsupported primary-content layout')
    start=found.start(); depth=0; end=None
    for m in re.finditer(rb'</?div\b[^>]*>',raw[start:],re.I):
        depth += -1 if m.group().startswith(b'</') else 1
        if depth==0: end=start+m.end();break
    if end is None: raise ValueError('unclosed primary-content region')
    declared=re.search(rb'charset\s*=\s*["\']?([\w-]+)',raw[:15000],re.I)
    http=re.search(r'charset=([\w-]+)',headers.get('Content-Type',headers.get('content-type','')),re.I)
    charset=http.group(1) if http else declared.group(1).decode('ascii') if declared else 'utf-8'
    fragment=raw[start:end].decode(charset,errors='strict')
    if '\ufffd' in fragment: raise ValueError('replacement character already present in primary content')
    outer_issue=None
    try: raw.decode(charset,errors='strict')
    except UnicodeDecodeError as exc: outer_issue={'start':exc.start,'end':exc.end,'reason':exc.reason}
    parser=Paragraphs(fragment);parser.feed(fragment)
    paragraphs=[]
    for i,p in enumerate(parser.rows):
        p.update(paragraph_id=i,raw_byte_start=start+len(fragment[:p['char_start']].encode(charset)),raw_byte_end=start+len(fragment[:p['char_end']].encode(charset)))
        paragraphs.append(p)
    # ASCII license evidence can be searched without lossy decoding of other HTML.
    license_match=re.search(rb'All articles published under.{0,250}Creative Commons.{0,160}Attribution.{0,80}ShareAlike.{0,100}',raw,re.I|re.S)
    if not license_match: raise ValueError('historical per-page CC BY-SA notice not found')
    evidence=license_match.group().decode(charset,errors='strict')
    if len(paragraphs)<5: raise ValueError('insufficient clean paragraphs')
    return {'charset':charset,'primary_byte_start':start,'primary_byte_end':end,'outer_html_decode_issue':outer_issue,
        'license_evidence_html':evidence,'license_evidence_byte_start':license_match.start(),
        'paragraphs':paragraphs,'retained_words':sum(p['word_count'] for p in paragraphs),
        'review_required':['Confirm byline attribution, original prose vs embedded quotations, genre and paragraph boundaries','Historical global license notice requires per-essay exception review','Do not count editorial standfirst or author biography as author prose']}

def acquire(row):
    slug=row['url'].rstrip('/').split('/')[-1]; folder=OUT/slug;folder.mkdir(exist_ok=True)
    result_file=folder/'extraction.json'
    if result_file.exists():
        cached=json.loads(result_file.read_text(encoding='utf8'))
        if cached['status']=='extracted_requires_review' and cached.get('extraction_version')==4: return cached
    result={'discovery':row,'label':None,'split':None,'status':'quarantined'}
    try:
        date_text=re.sub(r'(\d+)(?:st|nd|rd|th)',r'\1',row['date_from_listing'])
        publication=dt.datetime.strptime(date_text,'%d %b %Y')
        original=f'https://publicdomainreview.org/{publication:%Y/%m/%d}/{slug}/'
        api='https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':original,'timestamp':'20181231'})
        api_file=folder/'availability.json'
        if not api_file.exists():
            data,_,_=fetch(api,128*1024);api_file.write_bytes(data)
        availability=json.loads(api_file.read_bytes())
        snap=availability.get('archived_snapshots',{}).get('closest',{})
        stamp=snap.get('timestamp','')
        if not snap.get('available') or snap.get('status')!='200' or not (publication.strftime('%Y%m%d')<=stamp[:8]<='20211231'):
            raise ValueError('no eligible historical snapshot at requested date')
        archived=re.sub(r'^http:', 'https:',snap['url'])
        archived=re.sub(r'/web/(\d+)/',r'/web/\1id_/',archived)
        raw_file=folder/'snapshot.html'; receipt_file=folder/'receipt.json'
        if not raw_file.exists():
            raw,headers,resolved=fetch(archived)
            with LOCK:
                used=sum(p.stat().st_size for p in OUT.rglob('*.html'))
                if used+len(raw)>LIMIT: raise ValueError('50 MiB raw HTML ceiling reached')
                raw_file.write_bytes(raw)
            receipt={'requested_url':archived,'resolved_url':resolved,'original_url':original,'snapshot_timestamp':stamp,'retrieved_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'headers':headers,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
            save_json(receipt_file,receipt)
        raw=raw_file.read_bytes();receipt=json.loads(receipt_file.read_text(encoding='utf8'))
        if hashlib.sha256(raw).hexdigest()!=receipt['sha256']: raise ValueError('raw snapshot hash differs from receipt')
        resolved_capture=re.search(r'/web/(\d{14})(?:id_)?/',receipt['resolved_url'])
        if not resolved_capture or not (publication.strftime('%Y%m%d')<=resolved_capture.group(1)[:8]<='20211231'):
            raise ValueError('resolved archive capture outside eligible historical dates')
        receipt['resolved_snapshot_timestamp']=resolved_capture.group(1)
        save_json(receipt_file,receipt)
        parsed=extract(raw,receipt['headers'])
        metadata=[]
        for match in re.finditer(rb'<meta[^>]*(?:author|published_time|modified_time)[^>]*>',raw,re.I):
            metadata.append({'raw_byte_start':match.start(),'html':match.group().decode(parsed['charset'],errors='strict')})
        primary=raw[parsed['primary_byte_start']:parsed['primary_byte_end']].decode(parsed['charset'],errors='strict')
        author_evidence=[]
        for name in row['authors']:
            matches=list(re.finditer(re.escape(name),primary,re.I))
            author_evidence.append({'author_from_current_listing':name,'historical_primary_occurrences':len(matches),
                'contexts_html':[primary[max(0,m.start()-100):m.end()+150] for m in matches[:3]],
                'verified_author':False})
        title_match=re.search(rb'<title[^>]*>(.*?)</title>',raw,re.I|re.S)
        historical_title=html.unescape(title_match.group(1).decode(parsed['charset'],errors='strict')) if title_match else None
        result.update(status='extracted_requires_review',extraction_version=4,receipt=receipt,historical_title=historical_title,historical_metadata=metadata,
                      author_evidence=author_evidence,**parsed)
    except Exception as exc:
        result['error']=f'{type(exc).__name__}: {exc}'
    save_json(result_file,result)
    return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--authors',type=int,default=110);ap.add_argument('--workers',type=int,default=3);args=ap.parse_args()
    check(LIMIT,'corpus');OUT.mkdir(exist_ok=True)
    rows=[json.loads(x) for x in (ROOT/'corpus/pdr-discovery/pre-2019-essay-discovery.jsonl').read_text(encoding='utf8').splitlines()]
    # One essay per exact author set for initial acquisition; unresolved aliases remain review work.
    seen=set(); selected=[]
    for row in rows:
        key=tuple(row['authors'])
        if not key or key in seen:continue
        seen.add(key); selected.append(row)
        if len(selected)>=args.authors:break
    completed=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(acquire,selected):
            completed.append(result)
            print(json.dumps({'done':len(completed),'total':len(selected),'url':result['discovery']['url'],'status':result['status'],'words':result.get('retained_words',0),'error':result.get('error')}),flush=True)
    summary={'requested_author_sets':len(selected),'extracted_requires_review':sum(r['status']=='extracted_requires_review' for r in completed),'quarantined':sum(r['status']=='quarantined' for r in completed),'raw_html_bytes':sum(p.stat().st_size for p in OUT.rglob('*.html')),'rough_180word_capacity_max5_per_author_set':sum(min(5,r.get('retained_words',0)//180) for r in completed),'approved_labels':0}
    index=[];verified=0
    for r in completed:
        folder=OUT/r['discovery']['url'].rstrip('/').split('/')[-1]
        if r['status']=='extracted_requires_review':
            raw=(folder/'snapshot.html').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=r['receipt']['sha256']: raise ValueError('final source hash mismatch')
            for p in r['paragraphs']:
                if raw[p['raw_byte_start']:p['raw_byte_end']].decode(r['charset'])!=p['html']: raise ValueError('paragraph byte provenance mismatch')
                verified+=1
        index.append({'url':r['discovery']['url'],'title':r['discovery']['title'],'authors':r['discovery']['authors'],'status':r['status'],
                      'words':r.get('retained_words',0),'snapshot_timestamp':r.get('receipt',{}).get('resolved_snapshot_timestamp'),
                      'extraction_file':str(folder/'extraction.json')})
    summary['verified_paragraph_byte_ranges']=verified
    save_json(OUT/'source-audit-index.json',index)
    save_json(OUT/'summary.json',summary);print(json.dumps(summary),flush=True)

if __name__=='__main__': main()
