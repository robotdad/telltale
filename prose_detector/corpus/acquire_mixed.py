"""Inventory fresh corpus sources, acquire originals and compile explicit anchor locators."""
import argparse
import csv
import io
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlparse
from urllib.request import Request,urlopen
import xml.etree.ElementTree as ET

from prose_detector.common.paths import LOCAL_DATA,REPO_ROOT
from prose_detector.common.storage import check
from prose_detector.generation import api_batches as api
from prose_detector.generation.mixed_text import checked_anchor,read_lines,owner
from prose_detector.review.generated_collection import save,save_lines

ROOT=LOCAL_DATA/'mixed-text-v1/acquisition'
REPOS={'gum':('amir-zeldes/gum','master'),'amalgum':('gucorpling/amalgum','master')}
GENRES={'fiction','essays_reviews_memoir_personal_narrative','journalism_reportage','expository','poetry','correspondence'}


def gutenberg(refresh=True):
    url='https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv'
    cache=ROOT/'gutenberg-catalog.csv'
    if refresh or not cache.exists():
        check(64*1024**2)
        raw=get(url,limit=64*1024**2)
        ROOT.mkdir(parents=True,exist_ok=True)
        # The previous catalog is preserved when explicitly refreshing.
        if cache.exists() and cache.read_bytes()!=raw:
            old=cache.read_bytes()
            (ROOT/('gutenberg-catalog-'+api.sha(old)[:16]+'.csv')).write_bytes(old)
        cache.write_bytes(raw)
    raw=cache.read_bytes()
    local=Path('/local/telltale/library/historical/raw/gutenberg/metadata.csv')
    local_ids=set()
    if local.exists():
        with local.open(encoding='utf-8-sig',newline='') as stream:
            local_ids={r['id'] for r in csv.DictReader(stream)}
    old=read_lines(LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl')
    used={r['document_id'].removeprefix('pg:') for r in old if r['document_id'].startswith('pg:')}
    patterns=dict(fiction=r'fiction|stories|novels|tales',poetry=r'poetry|poems|verse',
        correspondence=r'correspondence|letters',essays_reviews_memoir_personal_narrative=r'essays|memoirs|autobiograph',
        journalism_reportage=r'newspapers|periodicals|journalism|magazines',
        expository=r'science|technology|history|philosophy|education|nature|politics')
    records=[]
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        if r.get('Type')!='Text' or 'en' not in re.split(r'[;,\s]+',r.get('Language','')):continue
        ident=r['Text#']
        terms=' '.join(r.get(k,'') for k in ('Title','Subjects','Bookshelves'))
        tags=[g for g,p in patterns.items() if re.search(p,terms,re.I)]
        records.append(dict(pg_id=ident,title=r['Title'],authors=r['Authors'],subjects=r.get('Subjects'),
            candidate_genres=tags,ebook_release_date=r.get('Issued'),original_publication_year=None,
            source_url='https://www.gutenberg.org/ebooks/'+ident,
            download_url='https://www.gutenberg.org/ebooks/'+ident+'.txt.utf-8',
            existing_local=ident in local_ids,used_in_old_collection=ident in used,
            review_status='candidate; verify source edition, author, genre and terms'))
    save_lines(ROOT/'gutenberg-candidates.jsonl',records)
    summary=dict(catalog_url=url,catalog_sha256=api.sha(raw),english_texts=len(records),
        candidate_genre_counts=dict(Counter(g for r in records for g in r['candidate_genres'])),
        existing_local=sum(r['existing_local'] for r in records),
        previously_selected=sum(r['used_in_old_collection'] for r in records),
        additional_to_local_pool=sum(not r['existing_local'] for r in records),
        counting_note='Overlapping discovery tags, not admitted genres or publication-year evidence')
    save(REPO_ROOT/'data/mixed-text-v1/acquisition/gutenberg-inventory.json',summary)
    return summary


def get(url,limit=32*1024**2):
    if urlparse(url).scheme not in ('https','http'):raise ValueError('Use an HTTP source URL')
    with urlopen(Request(url,headers={'User-Agent':'prose-detector research acquisition'}),timeout=60) as stream:
        raw=stream.read(limit+1)
    if len(raw)>limit:raise ValueError('Source exceeds bounded download size')
    return raw


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.suppressed=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','head','nav'):self.suppressed+=1
        if not self.suppressed and tag in ('p','div','br','li','h1','h2','h3','blockquote'):
            self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','head','nav'):self.suppressed=max(0,self.suppressed-1)
        if not self.suppressed and tag in ('p','div','li','blockquote'):self.parts.append('\n')
    def handle_data(self,text):
        if not self.suppressed:self.parts.append(text)


def inventory(name,limit):
    repo,branch=REPOS[name]
    checkout=ROOT/'repository-indices'/name
    checkout.parent.mkdir(parents=True,exist_ok=True)
    if not checkout.exists():
        subprocess.run(['git','clone','--filter=blob:none','--no-checkout','--depth','1',
                        '--branch',branch,'https://github.com/'+repo+'.git',str(checkout)],check=True,capture_output=True)
    subprocess.run(['git','-C',str(checkout),'fetch','--depth','1','origin',branch],check=True,capture_output=True)
    commit=subprocess.check_output(['git','-C',str(checkout),'rev-parse','FETCH_HEAD'],text=True).strip()
    tree=subprocess.check_output(['git','-C',str(checkout),'ls-tree','-r','--name-only',commit],text=True).splitlines()
    paths=[p for p in tree if p.endswith('.xml') and '/xml/' in '/'+p]
    records=[]
    # Spread the bounded metadata probe across corpus types before taking more of any type.
    buckets={}
    for path in paths:
        kind=Path(path).stem.split('_')[1]
        buckets.setdefault(kind,[]).append(path)
    order=[bucket[i] for i in range(max(map(len,buckets.values()),default=0)) for bucket in buckets.values() if i<len(bucket)]
    for path in order[:limit]:
        url='https://raw.githubusercontent.com/'+repo+'/'+commit+'/'+path
        raw=get(url)
        root=ET.fromstring(raw.decode('utf-8'))
        records.append(dict(repository=repo,revision=commit,path=path,metadata_url=url,
            metadata_sha256=api.sha(raw),attributes=root.attrib,admission='candidate_metadata_only'))
    save_lines(ROOT/(name+'-metadata.jsonl'),records)
    save(ROOT/(name+'-inventory.json'),dict(repository=repo,revision=commit,xml_documents=len(paths),
          metadata_fetched=len(records),paths=paths))
    summary=dict(repository=repo,revision=commit,xml_documents=len(paths),metadata_fetched=len(records),
                 source_type_counts={k:len(v) for k,v in buckets.items()})
    save(REPO_ROOT/'data/mixed-text-v1/acquisition'/(name+'-inventory.json'),summary)
    return summary


def acquire(manifest):
    records=read_lines(manifest)
    if len({r['document_id'] for r in records})!=len(records):raise ValueError('Duplicate source document IDs')
    check(32*1024**2,category='corpus')
    receipts=[]
    for r in records:
        check(32*1024**2,category='corpus')
        for field in ('document_id','url','genre','work_id','format','review_status'):
            if not r.get(field):raise ValueError('Missing source decision '+field)
        if r['genre'] not in GENRES or not isinstance(r.get('authors'),list):raise ValueError('Genre/authors invalid')
        folder=ROOT/'sources'/api.sha(r['document_id'].encode())[:24]
        receipt=folder/'receipt.json'
        if receipt.exists():
            old=json.loads(receipt.read_text())
            if any(old['decision'].get(k)!=r.get(k) for k in ('url','format','encoding')):
                raise ValueError('Use a new source version for changed URLs or extraction')
            if api.sha((folder/'original').read_bytes())!=old['raw_sha256']:raise ValueError('Original source changed')
            if api.sha((folder/'text.txt').read_bytes())!=old['text_sha256']:raise ValueError('Extracted source changed')
            if old['decision']!=r:
                old.update(decision_history=[*old.get('decision_history',[]),old['decision']],decision=r,reviewed_at=api.now())
                save(receipt,old)
            receipts.append(old)
            continue
        raw=get(r['url'])
        text=raw.decode(r.get('encoding','utf-8-sig'))
        if r['format']=='html':
            parser=PlainHTML();parser.feed(text);text=''.join(parser.parts)
        elif r['format']!='text':raise ValueError('Supported source formats are text and html')
        if not text.strip() or '\ufffd' in text:raise ValueError('Empty or damaged source decode')
        folder.mkdir(parents=True,exist_ok=True)
        # A prior crash's original must match before any derived artifact is written.
        if (folder/'original').exists() and (folder/'original').read_bytes()!=raw:
            raise ValueError('Interrupted acquisition has a different original')
        (folder/'original').write_bytes(raw)
        (folder/'text.txt').write_bytes(text.encode('utf-8'))
        item=dict(decision=r,raw_sha256=api.sha(raw),text_sha256=api.sha(text.encode()),
                  at=api.now(),private_folder=str(folder),transformation='decoded text, original layout retained' if r['format']=='text' else 'HTMLParser entity decoding; skip script/style/head/nav; block-tag newlines; no whitespace collapse')
        save(receipt,item)
        receipts.append(item)
    return dict(acquired=len(receipts),genres=dict(Counter(r['decision']['genre'] for r in receipts)))


def import_local(decision, original, text, locator, transformation, reservation=None):
    """Register a reproducible member/record from an already acquired archive.

    Original member bytes and decoded/reconstructed layout are separately hashed.
    This never replaces or edits the upstream archive or an earlier local source.
    """
    folder=ROOT/'sources'/api.sha(decision['document_id'].encode())[:24]
    receipt=folder/'receipt.json'
    item=dict(decision=decision,raw_sha256=api.sha(original),text_sha256=api.sha(text.encode()),
              private_folder=str(folder),upstream_locator=locator,transformation=transformation)
    if receipt.exists():
        old=json.loads(receipt.read_text(encoding='utf-8'))
        if any(old.get(k)!=item[k] for k in item):raise ValueError('Local source registration changed')
        if (folder/'original').read_bytes()!=original or (folder/'text.txt').read_bytes()!=text.encode():
            raise ValueError('Local snapshot changed')
        return old
    needed=len(original)+len(text.encode())
    if reservation is None:check(needed,category='corpus')
    else:
        if needed>reservation['remaining']:raise ValueError('Local source reservation exhausted')
        reservation['remaining']-=needed
    folder.mkdir(parents=True,exist_ok=True)
    for name,raw in [('original',original),('text.txt',text.encode())]:
        target=folder/name
        if target.exists() and target.read_bytes()!=raw:raise ValueError('Interrupted snapshot differs')
        target.write_bytes(raw)
    item['at']=api.now()
    save(receipt,item)
    return item


def draft(name):
    if name not in REPOS:raise ValueError('Use search --source gutenberg --genre GENRE for Gutenberg drafts')
    mapping={'fiction':'fiction','essay':'essays_reviews_memoir_personal_narrative','news':'journalism_reportage',
             'academic':'expository','textbook':'expository','poetry':'poetry','letter':'correspondence'}
    candidates=[]
    for item in read_lines(ROOT/(name+'-metadata.jsonl')):
        a=item['attributes']
        if a.get('type') not in mapping or not a.get('sourceURL'):continue
        date=a.get('dateCreated','')
        candidates.append(dict(document_id=a.get('id',item['path']),url=a['sourceURL'],genre=mapping[a['type']],
            authors=[a['author']] if a.get('author') else [],work_id=a['sourceURL'],year=int(date[:4]) if date[:4].isdigit() else None,
            date_evidence=dict(corpus_field=date,verified_writing_or_edition_year=False),
            rights_url='https://github.com/amir-zeldes/gum/blob/master/LICENSE.md' if name=='gum' else 'https://github.com/gucorpling/amalgum#license',
            rights_evidence='Corpus source ledger; verify the particular source and terms before approval',
            format='text' if urlparse(a['sourceURL']).path.endswith('.txt') else 'html',
            review_status='needs_date_rights_author_and_source_review',corpus_revision=item['revision'],title=a.get('title')))
    save_lines(ROOT/(name+'-source-drafts.jsonl'),candidates)
    return dict(source_drafts=len(candidates),status='review_queue')


def search_gutenberg(genre,query,limit):
    summary=gutenberg(refresh=True)
    candidates=[]
    candidates_by_holding=sorted(read_lines(ROOT/'gutenberg-candidates.jsonl'),
                                 key=lambda r:(r['existing_local'],int(r['pg_id'])))
    for r in candidates_by_holding:
        if genre not in r['candidate_genres'] or r['used_in_old_collection']:continue
        if query and query.casefold() not in (r['title']+' '+r['authors']+' '+str(r['subjects'])).casefold():continue
        candidates.append(dict(document_id='pg:'+r['pg_id'],url=r['download_url'],source_ref=r['source_url'],
            genre=genre,authors=[r['authors']],work_id='pg:'+r['pg_id'],title=r['title'],year=None,
            date_evidence='Need original work/edition year from saved source; ebook release is separate',
            rights_url=r['source_url'],rights_evidence='Inspect the downloaded rights notice',
            format='text',review_status='candidate_intake',existing_local=r['existing_local']))
        if len(candidates)>=limit:break
    save_lines(ROOT/('gutenberg-'+genre+'-source-drafts.jsonl'),candidates)
    return dict(upstream_catalog_sha256=summary['catalog_sha256'],source_drafts=len(candidates),
                status='ready_for_local_acquisition_and_source_review')


def propose(manifest,out):
    candidates=[]
    from prose_detector.common.passage_boundaries import sentence_end
    for r in read_lines(manifest):
        folder=ROOT/'sources'/api.sha(r['document_id'].encode())[:24]
        receipt=json.loads((folder/'receipt.json').read_text())
        raw=(folder/'text.txt').read_bytes()
        if api.sha(raw)!=receipt['text_sha256']:raise ValueError('Source changed')
        text=raw.decode('utf-8')
        tokens=list(re.finditer(r'\S+',text))
        # A deterministic review queue, not admission. Natural forms need unit/line review.
        if r['genre'] in ('poetry','correspondence'):
            candidates.append(dict(unit_id=r['document_id']+'-natural',document_id=r['document_id'],
                parent_offsets=[0,len(text)],review_status='needs_complete_unit_and_context_boundaries'))
            continue
        ends=[i+1 for i,t in enumerate(tokens) if sentence_end(t.group())]
        for number,start in enumerate([s for s in [0]+ends if s>=200][:1]):
            possible=[e for e in ends if 450<=e-start<=550 and len(tokens)-e>=200]
            if not possible:continue
            end=min(possible,key=lambda e:abs(e-start-500))
            candidates.append(dict(unit_id=r['document_id']+'-'+str(number+1),document_id=r['document_id'],
                before_start=tokens[max(0,start-200)].start(),anchor_start=tokens[start].start(),
                anchor_end=tokens[end-1].end(),after_end=tokens[min(len(tokens)-1,end+199)].end(),
                review_status='needs_boundary_and_content_review'))
    if out.exists():raise FileExistsError('Preserve earlier review queues')
    save_lines(out,candidates)
    return dict(candidate_anchors=len(candidates),status='review_queue')


def anchors(spec,out):
    rows=[]
    old=read_lines(LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl')
    old_hashes={api.sha(' '.join(r['text'].casefold().split()).encode()) for r in old}
    for r in read_lines(spec):
        folder=ROOT/'sources'/api.sha(r['document_id'].encode())[:24]
        source=json.loads((folder/'receipt.json').read_text())
        meta=source['decision']
        if (meta['review_status']!='approved_source' or not isinstance(meta.get('year'),int)
                or meta['year']>2021 or not meta.get('date_evidence') or not meta.get('rights_url')
                or not meta.get('rights_evidence')):
            raise ValueError('Review local source date and rights before admitting anchors')
        raw=(folder/'text.txt').read_bytes()
        if api.sha(raw)!=source['text_sha256'] or api.sha((folder/'original').read_bytes())!=source['raw_sha256']:
            raise ValueError('Source integrity failure')
        text=raw.decode('utf-8')
        a,b,c,d=r['before_start'],r['anchor_start'],r['anchor_end'],r['after_end']
        if not 0<=a<=b<c<=d<=len(text):raise ValueError('Invalid contiguous source offsets')
        anchor=text[b:c]
        if api.sha(' '.join(anchor.casefold().split()).encode()) in old_hashes:raise ValueError('Exact old-unit duplicate')
        row=dict(unit_id=r['unit_id'],genre=meta['genre'],split=r['split'],group=r['group'],text=anchor,
                 text_sha256=api.sha(anchor.encode()),before=text[a:b],after=text[c:d],source_ref=meta['url'],
                 document_id=meta['document_id'],work_id=r.get('work_id',meta['work_id']),authors=meta['authors'],year=meta['year'],
                 source_work_id=meta['work_id'],date_evidence=meta['date_evidence'],
                 source_sha256=source['raw_sha256'],decoded_text_sha256=source['text_sha256'],
                 offsets=dict(before=[a,b],anchor=[b,c],after=[c,d]),review_status=r['review_status'])
        if row['review_status']!='approved_anchor':raise ValueError('Need explicit anchor review')
        if 'eligible_conditions' in r:row['eligible_conditions']=r['eligible_conditions']
        rows.append(checked_anchor(row))
    # Existing author/work leakage components remain reserved in the prior freeze.
    old_authors={re.sub(r'\W+','',a.casefold()) for r in old for a in r['authors']}
    old_works={r['work_id'] for r in old}
    groups={}
    hashes=set()
    for r in rows:
        if r['work_id'] in old_works or any(re.sub(r'\W+','',a.casefold()) in old_authors for a in r['authors']):
            raise ValueError('Old author/work overlap; record an explicit successor decision before admission')
        if r['text_sha256'] in hashes:raise ValueError('Duplicate new anchor')
        hashes.add(r['text_sha256'])
        for key in ['work:'+r['work_id'],*['author:'+re.sub(r'\W+','',a.casefold()) for a in r['authors']]]:
            if groups.setdefault(key,r['split'])!=r['split']:raise ValueError('Author/work crosses splits')
    if out.exists():raise FileExistsError('Anchor output already exists')
    save_lines(out,rows)
    public=REPO_ROOT/'data/mixed-text-v1/acquisition'
    save(public/'anchor-summary.json',dict(anchors=len(rows),genre_counts=dict(Counter(r['genre'] for r in rows)),
        split_counts=dict(Counter(r['split'] for r in rows)),postwar=sum(r['year']>=1945 for r in rows),
        private_manifest_sha256=api.sha(out.read_bytes()),source_overlap_policy='new author/work groups'))
    return dict(anchors=len(rows))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['inventory','search','draft','acquire','propose','anchors'])
    p.add_argument('--source',choices=[*REPOS,'gutenberg'])
    p.add_argument('--refresh',action='store_true')
    p.add_argument('--genre',choices=sorted(GENRES))
    p.add_argument('--query',default='')
    p.add_argument('--limit',type=int,default=12)
    p.add_argument('--manifest',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.limit<1:raise ValueError('Positive metadata limit required')
    with owner(ROOT):
        if args.action=='inventory':result=gutenberg(refresh=True) if args.source=='gutenberg' else inventory(args.source,args.limit)
        elif args.action=='search':
            if args.source!='gutenberg' or not args.genre:raise ValueError('Search requires Gutenberg and a study genre')
            result=search_gutenberg(args.genre,args.query,args.limit)
        elif args.action=='draft':result=draft(args.source)
        elif args.action=='acquire':result=acquire(args.manifest)
        else:
            if not args.out.resolve().is_relative_to(LOCAL_DATA.resolve()):raise ValueError('Human anchors must stay private')
            result=propose(args.manifest,args.out) if args.action=='propose' else anchors(args.manifest,args.out)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
