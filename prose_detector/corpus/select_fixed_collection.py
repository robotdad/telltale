"""Select the authorized fixed allocation with author/work and duplicate caps."""
import argparse
import json
import re
from collections import Counter,defaultdict
from pathlib import Path
from prose_detector.corpus.collect_fixed_plan import *

def identity(name):
    return name.casefold() if name.startswith('blogger-id:') else author_key(name)

def alias_map(rows):
    groups=Groups()
    names={a for r in rows for a in r['authors'] if not a.startswith('blogger-id:')}
    for bundle in json.loads((REPO_ROOT/'configs/author_aliases.json').read_text(encoding='utf-8')):
        names.update(bundle['names'])
        for a in bundle['names'][1:]:groups.union('author:'+identity(bundle['names'][0]),'author:'+identity(a))
    link_names(groups,names)
    return {identity(a):groups.find('author:'+identity(a)) for a in names}

def row_text(row):
    return row['variants'][-1]['text'] if row['variants'] else row['text']

def canonical_work(row):
    if row['source_id']=='bnc' and row['genre']!='correspondence':
        if row['allocation_cell']=='bnc-today':
            return row['document_id']+':article-div:'+str(row['locator'].get('div_index'))
        return 'bnc-title:'+sha(re.sub(r'\W+','',row['publication'].casefold()))[:24]
    if '/OUP/' in row['document_id']:
        return 'oanc-book:'+row['document_id'].split('/OUP/',1)[1].split('/')[0]
    return row['work_id']

def group_rows(rows):
    groups=Groups()
    names={a for r in rows for a in r['authors'] if not a.startswith('blogger-id:')}
    link_names(groups,names)
    for bundle in json.loads((REPO_ROOT/'configs/author_aliases.json').read_text(encoding='utf-8')):
        for a in bundle['names'][1:]:groups.union('author:'+identity(bundle['names'][0]),'author:'+identity(a))
    for row in rows:
        names=['author:'+identity(a) for a in row['authors']]
        work='work:'+row['work_id']
        for name in names:groups.union(work,name)
        for aid in row.get('bnc_author_ids',[]):groups.union(work,'bnc-author:'+aid)
        if row['source_id']=='oanc-icic':groups.union(work,'reserved-source:oanc-icic')
        if row['allocation_cell']=='bnc-today':groups.union(work,'reserved-publication:bnc-today')
        if row['source_id']=='bnc' and row['genre']=='correspondence' and 'Leeds United' in row['publication']:
            groups.union(work,'anonymous-source:leeds-email-list')
        if '/OUP/' in row['document_id']:
            groups.union(work,'oanc-book:'+row['document_id'].split('/OUP/',1)[1].split('/')[0])
    return groups

def shingles(text):
    ts=re.findall(r"\w+",text.casefold())
    return {' '.join(ts[i:i+8]) for i in range(len(ts)-7)}

def select(pool,excluded_ids=()):
    pool=[{**r,'work_id':canonical_work(r)} for r in pool]
    groups=group_rows(pool)
    aliases=alias_map(pool)
    selected=[];decisions=[];counts=Counter();author_long=Counter();author_all=Counter();works=Counter();anon=Counter();bloggers=set()
    source_hashes=set();inverted=defaultdict(set);selected_shingles=[]
    banned=set(excluded_ids)
    old=jl(REPO_ROOT/'data/usage/length-v1-humans.jsonl')
    quarantined_documents={r['document_id'] for r in old if r['source_quarantined']}
    # Scarce natural units first reserve their authors across every genre.
    order=[('poetry','gutenberg-historical'),('correspondence','gutenberg-historical'),
           ('fiction','hosted-novels'),('poetry','bnc'),(GENRES[1],'bnc'),(GENRES[1],'pdr'),
           ('correspondence','gutenberg-shoghi-letters'),('correspondence','bnc'),
           ('correspondence','oanc-icic'),(GENRES[1],'blog-authorship'),
           ('fiction','gutenberg-postwar'),('fiction','gutenberg-historical'),
           (GENRES[1],'gutenberg-historical'),(GENRES[2],'gutenberg-historical'),
           ('expository','gutenberg-historical'),(GENRES[2],'bnc-today'),
           (GENRES[2],'oanc-slate'),('expository','oanc-expository'),('expository','bnc'),('fiction','bnc')]
    # One passage per hosted work. All four are grouped by coauthorship.
    hosted_docs=set()
    for genre,cell in order:
        target=QUOTAS[genre][cell]
        rs=[r for r in pool if r['genre']==genre and r['allocation_cell']==cell]
        def priority(r):
            exact_old=any(v['sha256']==sha(row_text(r)) for v in next((x['variants'] for x in old if x['document_id']==r['document_id']),[]))
            return (not exact_old, not bool(r.get('old_candidate_id')),sha(r['excerpt_id']+VERSION))
        for row in sorted(rs,key=priority):
            if counts[(genre,cell)]>=target:break
            rid=row['excerpt_id'];natural=genre in {'poetry','correspondence'}
            authors=sorted({aliases.get(identity(a),'author:'+identity(a)) for a in row['authors']})
            work=row['work_id'];why=None
            if rid in banned:why='content review rejected candidate'
            elif row['document_id'] in quarantined_documents:why='unresolved earlier source quarantine'
            elif re.search(r'\[Click (?:for|here)',row_text(row),re.I):why='embedded navigation instruction'
            elif row['source_id']=='gutenberg-historical' and re.search(r'\[\d{1,3}\]',row_text(row)):why='source editorial page/footnote marker'
            elif cell=='hosted-novels' and work in hosted_docs:why='one hosted passage per work'
            elif any(author_all[a]>=5 for a in authors):why='five total units per known author'
            elif not natural and any(author_long[a]>=4 for a in authors):why='four long units per known author'
            elif not natural and works[work]>=2:why='two long passages per work'
            elif source_hashes.intersection({sha(norm(row_text(row)).casefold())}):why='exact normalized duplicate'
            elif cell=='blog-authorship' and row['author_id'] in bloggers:why='one post per blogger'
            elif genre=='correspondence' and row['source_id']=='bnc' and not authors and anon[work]>=5:why='five anonymous units per BNC donor-document'
            if why:decisions.append({'excerpt_id':rid,'decision':'not_selected','reason':why});continue
            ss=shingles(row_text(row));hits=Counter(j for s in ss for j in inverted.get(s,()))
            near=[j for j,n in hits.items() if n/max(1,min(len(ss),len(selected_shingles[j])))>=.8]
            if near:
                decisions.append({'excerpt_id':rid,'decision':'not_selected','reason':'80% eight-token-shingle containment','overlaps':[selected[j]['excerpt_id'] for j in near]});continue
            if not natural:
                loc=row['locator']
                interval=loc.get('offsets')
                if interval and any(p['document_id']==row['document_id'] and p['locator'].get('offsets') and
                                    max(interval[0],p['locator']['offsets'][0])<min(interval[1],p['locator']['offsets'][1]) for p in selected):
                    decisions.append({'excerpt_id':rid,'decision':'not_selected','reason':'overlapping source intervals'});continue
            item=dict(row)
            item['leakage_group']='component:'+sha(groups.find('work:'+work))[:24]
            item['selection_order']=len(selected)
            selected.append(item);counts[(genre,cell)]+=1;works[work]+=not natural
            for a in authors:
                author_all[a]+=1;author_long[a]+=not natural
            if cell=='hosted-novels':hosted_docs.add(work)
            if cell=='blog-authorship':bloggers.add(row['author_id'])
            if genre=='correspondence' and row['source_id']=='bnc' and not authors:anon[work]+=1
            source_hashes.add(sha(norm(row_text(row)).casefold()))
            j=len(selected_shingles);selected_shingles.append(ss)
            for s in ss:inverted[s].add(j)
            decisions.append({'excerpt_id':rid,'decision':'selected','reason':'fixed cell, deterministic priority, caps and duplicate checks passed'})
    gaps=[{'genre':g,'source':c,'target':n,'selected':counts[(g,c)],'missing':n-counts[(g,c)]} for g,cs in QUOTAS.items() for c,n in cs.items() if counts[(g,c)]!=n]
    return selected,decisions,gaps

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--pool',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--rejects',type=Path)
    args=ap.parse_args()
    if (REPO_ROOT/'data/collections'/VERSION/'freeze.json').exists():
        raise RuntimeError('Collection is frozen; selection into this version is prohibited')
    excluded=[]
    if args.rejects and args.rejects.exists():
        excluded=[r['excerpt_id'] for r in jl(args.rejects) if r['accepted'] is False]
    rows,decisions,gaps=select(jl(args.pool),excluded)
    write_jl(args.out/'selection.private.jsonl',rows)
    write_jl(args.out/'selection-decisions.jsonl',decisions)
    report={'status':'selected_pending_validation' if not gaps else 'selection_has_gaps','selected':len(rows),'gaps':gaps,
            'genre_source_counts':dict(Counter(r['genre']+'|'+r['allocation_cell'] for r in rows)),
            'period_counts':dict(Counter(r['period'] for r in rows))}
    save_json(args.out/'selection-status.json',report);print(json.dumps(report,indent=2))

if __name__=='__main__':main()
