"""Repeatable private successor collection intake and candidate construction.

No detector scoring, model review, generation, or modification of old freezes.
"""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import io
import json
from pathlib import Path
import re
from urllib.request import Request,urlopen
import xml.etree.ElementTree as ET
import zipfile

from prose_detector.common.paths import LOCAL_DATA,STUDY_ROOT,REPO_ROOT
from prose_detector.common.author_identity import key,link_names
from prose_detector.common.storage import check
from prose_detector.corpus import acquire_mixed as intake
from prose_detector.corpus.build_corpus_v3 import Groups
from prose_detector.corpus.collect_fixed_plan import year_values
from prose_detector.common.passage_boundaries import sentence_end
from prose_detector.generation import api_batches as api
from prose_detector.generation.mixed_text import read_lines
from prose_detector.review.generated_collection import save,save_lines

ROOT=intake.ROOT
GENRES=('fiction','essays_reviews_memoir_personal_narrative','journalism_reportage','expository','poetry','correspondence')
POEMS='109 258 262 263 312 317 353 400 409 424 579 617 679 845 937 962 1031 1034 1035 1186 1567'.split()
LETTERS='405 603 886 4206 6467 6823 6876 10610 11011 11017 20452 44553 29949 8901 8376 2323 6702 5132 9803 10202 36218 36345 38035 38091 38214 42557 42578 49182 53168 55854 55986 56130 60992 66908 76626 12544 13018 13471 16623 20023 20560 24862'.split()


def old_rows():return read_lines(LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl')


def author_id(name):
    return name if name.startswith('blogger-id:') else key(name)


def alias_bundles():
    return [*json.loads((REPO_ROOT/'configs/author_aliases.json').read_text()),
            *json.loads((REPO_ROOT/'configs/mixed_human_author_aliases.json').read_text())]


def clean_pg_author(value):
    return re.split(r',\s*(?:-?\d|approximately)',value)[0].strip()


def acquire_pg():
    intake.gutenberg(refresh=True)
    catalog={r['pg_id']:r for r in read_lines(ROOT/'gutenberg-candidates.jsonl')}
    drafts=[]
    for genre,ids in [('poetry',POEMS),('correspondence',LETTERS)]:
        for ident in ids:
            r=catalog[ident]
            drafts.append(dict(document_id='pg:'+ident,url=r['download_url'],source_ref=r['source_url'],
                genre=genre,authors=[clean_pg_author(r['authors'].split(';')[0])],work_id='pg:'+ident,
                title=r['title'],year=None,date_evidence='pending original source review',
                rights_url=r['source_url'],rights_evidence='pending downloaded Gutenberg notice review',
                format='text',review_status='candidate_intake',catalog_authors=r['authors']))
    save_lines(ROOT/'expansion-pg-intake.jsonl',drafts)
    # Two independent sources at a time. Each has its own immutable receipt.
    def one(r):
        receipt=ROOT/'sources'/api.sha(r['document_id'].encode())[:24]/'receipt.json'
        if receipt.exists():
            retained=json.loads(receipt.read_text(encoding='utf-8'))
            for name,digest in [('original',retained['raw_sha256']),('text.txt',retained['text_sha256'])]:
                if api.sha((receipt.parent/name).read_bytes())!=digest:raise ValueError('Retained source changed')
            return dict(document_id=r['document_id'],state='saved')
        path=ROOT/'intake-manifests'/(r['document_id'].replace(':','-')+'.jsonl')
        save_lines(path,[r])
        try:
            intake.acquire(path)
            return dict(document_id=r['document_id'],state='saved')
        except Exception as error:return dict(document_id=r['document_id'],state='failed',error=str(error))
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(one,drafts))
    save(ROOT/'expansion-pg-intake-status.json',outcomes)
    return dict(states=dict(Counter(r['state'] for r in outcomes)),failed=[r for r in outcomes if r['state']!='saved'])


def expand_blogs():
    path=ROOT/'blogtext-prefix-128MiB.csv.part'
    if path.exists():return dict(saved_bytes=path.stat().st_size,reused=True)
    limit=128*1024**2
    check(limit,category='corpus')
    url='https://huggingface.co/datasets/tasksource/blog_authorship_corpus/resolve/8d658f1/blogtext.csv'
    request=Request(url,headers={'Range':f'bytes=0-{limit-1}','User-Agent':'prose-detector source acquisition'})
    partial=path.with_suffix('.downloading')
    if partial.exists():raise FileExistsError('Inspect retained partial acquisition before retrying')
    with urlopen(request,timeout=90) as response:
        content_range=response.headers.get('Content-Range','')
        if response.status!=206 or not content_range.startswith(f'bytes 0-{limit-1}/'):
            raise ValueError('Upstream did not honor the exact bounded range')
        with partial.open('xb') as stream:
            total=0
            while True:
                raw=response.read(min(1024**2,limit-total+1))
                if not raw:break
                total+=len(raw)
                if total>limit:raise ValueError('Unexpected oversized response')
                stream.write(raw)
    if total!=limit:raise ValueError('Incomplete range retained')
    # Verify the old prefix before accepting the expanded immutable snapshot.
    old=(STUDY_ROOT/'source-feasibility-20261205/blogtext-prefix.csv.part').read_bytes()
    with partial.open('rb') as stream:
        if stream.read(len(old))!=old:raise ValueError('Pinned upstream content differs from prior prefix')
    partial.rename(path)
    save(ROOT/'blogtext-prefix-128MiB-receipt.json',dict(url=url,bytes=total,content_range=content_range,
         sha256=api.sha(path.read_bytes()),prior_prefix_verified=True,at=api.now(),
         partial_csv_policy='Only complete parsed records; final truncated UTF-8/CSV record excluded'))
    return dict(saved_bytes=total)


def blocked_authors(names):
    old={a for r in old_rows() for a in r['authors']}
    groups=Groups()
    link_names(groups,set(names)|old)
    for bundle in alias_bundles():
        for name in bundle['names'][1:]:groups.union('author:'+key(bundle['names'][0]),'author:'+key(name))
    blocked={groups.find('author:'+key(a)) for a in old}
    return groups,blocked


def windows(text):
    """Sentence-aligned 500-word anchors with at least 100 context words per side."""
    tokens=list(re.finditer(r'\S+',text))
    ends=[i+1 for i,t in enumerate(tokens) if sentence_end(t.group())]
    selected=[]
    for start in ends:
        if start<100 or any(start<end+100 for _,end in selected):continue
        choices=[e for e in ends if 450<=e-start<=550 and len(tokens)-e>=100]
        if not choices:continue
        end=min(choices,key=lambda e:abs(e-start-500))
        selected.append((start,end))
        yield dict(before_start=tokens[start-100].start(),anchor_start=tokens[start].start(),
                   anchor_end=tokens[end-1].end(),after_end=tokens[end+99].end())
        if len(selected)>=2:return


def bnc_text(raw):
    root=ET.fromstring(raw).find('wtext')
    if root is None:return '',[]
    parts=[];divs=[]
    def walk(node):
        if node.tag in {'head','note','bibl','table','quote','lg','l'}:return
        if node.tag=='s':
            if any(n.tag in {'gap','unclear','trunc'} for n in node.iter()):parts.append('\n\n[OMITTED SOURCE GAP]\n\n');return
            value=''.join(node.itertext()).strip()
            if value:parts.append(value+' ')
        else:
            begin=sum(map(len,parts))
            for child in node:walk(child)
            if node.tag in {'p','div'}:parts.append('\n\n')
            if node.tag=='div':divs.append((begin,sum(map(len,parts)),node.get('n')))
    walk(root)
    return ''.join(parts),divs


def prose():
    check(256*1024**2,category='corpus')
    reservation={'remaining':256*1024**2}
    metas=read_lines(STUDY_ROOT/'corpus/bnc/document-inventory.jsonl')
    pg_names={a for p in (ROOT/'sources').glob('*/receipt.json')
              for a in json.loads(p.read_text(encoding='utf-8'))['decision']['authors']
              if json.loads(p.read_text(encoding='utf-8'))['decision']['document_id'].startswith('pg:')}
    groups,blocked=blocked_authors([a['name'] for m in metas for a in m['authors'] if a['name']]+list(pg_names))
    blocked.update(groups.find('author:'+key(a)) for a in pg_names)
    old=old_rows();old_docs={r['document_id'] for r in old}
    old_titles={re.sub(r'\W+','',r.get('publication','').casefold()) for r in old if r['source_id']=='bnc'}
    rows=[];counts=Counter();authors=Counter();work_counts=Counter();rejections=Counter()
    with zipfile.ZipFile(STUDY_ROOT/'corpus/bnc/2554.zip') as archive:
        for meta in sorted(metas,key=lambda m:api.sha(m['document_id'].encode())):
            if not meta['written'] or meta['document_id'] in old_docs:continue
            cs=meta['classifications']
            genre='fiction' if 'W fict prose' in cs else 'journalism_reportage' if any(c.startswith('W newsp') for c in cs) else 'expository' if any(c.startswith('W nonAc:') for c in cs) else None
            if not genre or counts[genre]>=100:continue
            names=sorted({a['name'] for a in meta['authors'] if a['name']})
            keys={groups.find('author:'+key(a)) for a in names}
            title='; '.join(meta['titles'])
            titlekey=re.sub(r'\W+','',title.casefold())
            if not titlekey or titlekey in old_titles or keys&blocked or any(authors[k]>=4 for k in keys):continue
            if genre!='journalism_reportage' and not names:continue
            if 'bookworm' in title.casefold():continue
            years=year_values(meta['creation']) or year_values(meta['date_evidence'])
            if not years or min(years)<1945 or max(years)>2021:continue
            raw=archive.read(meta['archive_member'])
            if api.sha(raw)!=meta['raw_sha256']:raise ValueError('BNC source hash')
            text,divs=bnc_text(raw)
            pieces=divs if genre=='journalism_reportage' else [(0,len(text),None)]
            # Leaf divisions avoid mixing newspaper articles.
            if genre=='journalism_reportage':pieces=[d for d in divs if not any(d[0]<=e[0] and e[1]<=d[1] and e!=d for e in divs)]
            for start,end,div in pieces:
                work='bnc-article:'+meta['document_id']+':'+str(div) if genre=='journalism_reportage' else 'bnc-title:'+api.sha(titlekey.encode())[:24]
                if work_counts[work]>=2:continue
                for loc in windows(text[start:end]):
                    loc={k:v+start for k,v in loc.items()}
                    selected=text[loc['before_start']:loc['after_end']]
                    if '[OMITTED SOURCE GAP]' in selected or re.search(r'https?://|www\.|\ufffd|\x00',selected):
                        rejections['source gap/URL/encoding']+=1;continue
                    if counts[genre]>=100 or work_counts[work]>=2 or any(authors[k]>=4 for k in keys):break
                    decision=dict(document_id=meta['document_id'],url='https://www.natcorp.ox.ac.uk/',genre=genre,authors=names,
                        work_id='bnc-document:'+meta['document_id'],title=title,year=min(years),
                        date_evidence=dict(creation=meta['creation'],publication=meta['date_evidence'],interpretation='BNC bibliographic/creation date; not historical subject dates'),
                        rights_url='https://www.natcorp.ox.ac.uk/docs/licence.html',rights_evidence='Retained BNC licence.html; research use, no redistribution of text',
                        format='bnc_xml',review_status='approved_source',genre_evidence=cs)
                    source=intake.import_local(decision,raw,text,dict(archive='study://corpus/bnc/2554.zip',member=meta['archive_member']),
                        'XML sentence itertext; preserve paragraph breaks; exclude headings/quotes/notes/tables; explicit gaps block anchors',reservation=reservation)
                    # Work is the article or book; source receipt remains the complete original member.
                    aid='new-human-'+api.sha((meta['document_id']+json.dumps(loc,sort_keys=True)).encode())[:20]
                    rows.append(dict(unit_id=aid,document_id=meta['document_id'],genre=genre,authors=names,work_id=work,year=min(years),
                        author_components=sorted(keys),group_hint=('publication:'+titlekey) if not names else None,**loc,
                        review_status='approved_anchor',selection_basis='source classification, date, disjoint authors/work, gap/encoding and sentence-boundary checks',
                        source_sha256=source['raw_sha256']))
                    counts[genre]+=1;work_counts[work]+=1
                    for k in keys:authors[k]+=1
    # Personal narratives from the expanded upstream snapshot, retaining record coordinates.
    path=ROOT/'blogtext-prefix-128MiB.csv.part'
    raw=path.read_bytes();csv.field_size_limit(2**24)
    # A final partial UTF-8 sequence belongs to the incomplete CSV record only.
    decoded=raw.decode('utf-8',errors='ignore')
    reader=csv.DictReader(io.StringIO(decoded),strict=True)
    blocked_blogs={a for r in old for a in r['authors'] if a.startswith('blogger-id:')}
    blogcounts=Counter()
    try:
        for number,row in enumerate(reader,1):
            if counts[GENRES[1]]>=100:break
            author='blogger-id:'+str(row.get('id',''))
            text=row.get('text') or ''
            if author in blocked_blogs or blogcounts[author]>=4 or len(text.split())<850:continue
            if re.search(r'\b(?:forwarded message|original message|lyrics|reposted|reprinted|copyright|posted by someone|from the associated press)\b|\ufffd|\x00',text,re.I):continue
            years=year_values(row.get('date'))
            if not years or min(years)<1945 or max(years)>2021:continue
            loc=next(windows(text),None)
            if not loc:continue
            doc='blog-prefix-row:'+str(number)
            decision=dict(document_id=doc,url='https://huggingface.co/datasets/tasksource/blog_authorship_corpus',
                genre=GENRES[1],authors=[author],work_id=doc,title='Personal blog post '+row['date'],year=min(years),
                date_evidence=dict(post_date=row['date'],corpus_year=2004),rights_url='https://u.cs.biu.ac.il/~koppel/BlogCorpus.htm',
                rights_evidence='Blog Authorship Corpus noncommercial research permission; source IDs preserved; text never redistributed',
                format='csv_record',review_status='approved_source',genre_evidence='Personal blog post; explicit repost/lyrics screen; semantic spot-check recorded separately')
            original=json.dumps(row,ensure_ascii=False).encode()
            source=intake.import_local(decision,original,text,dict(archive=str(path.relative_to(LOCAL_DATA)),
                archive_sha256=api.sha(raw),record_number_1based=number,field='text'),
                'CSV parsing only; original text field and paragraph layout retained; original stores complete parsed record',reservation=reservation)
            rows.append(dict(unit_id='new-human-'+api.sha(doc.encode())[:20],document_id=doc,genre=GENRES[1],authors=[author],
                work_id=doc,year=min(years),author_components=[author],group_hint=None,**loc,review_status='approved_anchor',
                source_sha256=source['raw_sha256'],selection_basis='Dated personal post; complete CSV record, author novelty, layout and sentence-boundary checks'))
            counts[GENRES[1]]+=1;blogcounts[author]+=1
    except csv.Error:rejections['incomplete final CSV record']+=1
    save_lines(ROOT/'prose-anchor-candidates.jsonl',rows)
    return dict(counts=dict(counts),rejections=dict(rejections),status='pending recorded content spot-check and final validation')


def natural_candidates():
    candidates=[]
    nl=r'\r?\n'
    for genre,ids in [('poetry',POEMS),('correspondence',LETTERS)]:
        for ident in ids:
            folder=ROOT/'sources'/api.sha(('pg:'+ident).encode())[:24]
            if not (folder/'receipt.json').exists():continue
            source=json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
            text=(folder/'text.txt').read_bytes().decode('utf-8')
            begin=re.search(r'\*\*\* START[^\n]*\n',text)
            end=re.search(r'\*\*\* END',text)
            if not begin or not end:continue
            if genre=='poetry':
                heads=list(re.finditer(r'(?:\r?\n[ \t]*){3,}(?P<title>[^\r\n]{2,100})\r?\n(?:[ \t]*\r?\n){1,}',text))
                heads=[h for h in heads if begin.end()<h.start()<end.start() and 1<=len(h['title'].split())<=12
                       and not re.fullmatch(r'[\dIVXLCDMivxlcdm. \t]+',h['title'])]
                for index,h in enumerate(heads):
                    b=h.start('title');e=heads[index+1].start() if index+1<len(heads) else end.start()
                    while e>b and text[e-1].isspace():e-=1
                    value=text[b:e];lines=[l.strip() for l in value.splitlines()[1:] if l.strip()]
                    if not 40<=len(value.split())<=850 or len(lines)<4:continue
                    if sum(len(l.split())<=14 for l in lines)/len(lines)<.8:continue
                    if re.search(r'project gutenberg|transcrib|\[illustration|copyright|biographical|introduction|contents',value,re.I):continue
                    candidates.append(dict(document_id='pg:'+ident,genre=genre,heading=h['title'].strip(),
                        anchor_start=b,anchor_end=e,before_start=b,after_end=e,eligible_conditions=['append','prepend'],
                        preview_start=value[:160],preview_end=value[-180:],words=len(value.split()),
                        review_status='needs_natural_boundary_attribution_review'))
            else:
                # Explicit salutations followed by an author signature or closing.
                salutations=list(re.finditer(r'(?m)^[ \t_"“]*(?:(?:MY|My|VERY|Very|Most|MOST|REVD\.? AND|REVEREND AND|Rev\.? and|Reverend and) )?(?:DEAR|Dear|DEAREST|Dearest)\b[^\r\n]{0,110}',text))
                signature_names={
                    '405':r'(?:R\.?\s*H\.?\s*D\.?|RICHARD|DICK)', '603':r'(?:G\.?|GEORGE)\s+BORROW',
                    '4206':r'(?:FRANKLIN\s+K\.?\s+LANE|F\.?\s*K\.?\s*L\.?)',
                    '6467':r'(?:THEODORE\s+ROOSEVELT|YOUR\s+(?:FATHER|LOVING\s+FATHER|AFFECTIONATE\s+FATHER))',
                    '20452':r'(?:E\.?\s*F\.?\s*G\.?|EDWARD\s+FITZGERALD)',
                    '44553':r'(?:S\.?\s*T\.?\s*C\.?|S\.?\s*T\.?\s*COLERIDGE)',
                    '8901':r'(?:BYRON|B\.?|NOEL\s+BYRON)', '36218':r'(?:A\.?\s*B\.?|AMBROSE(?:\s+BIERCE)?|BIERCE)',
                    '36345':r'(?:DAVID\s+RICARDO|D\.?\s*RICARDO)',
                    '38035':r'(?:HENRY\s+JAMES|H\.?\s*J\.?|HENRY)',
                    '38091':r'(?:W\.?\s*J\.?|WILLIAM\s+JAMES|WM\.?\s*JAMES|WILLIAM)',
                    '38214':r'(?:ACTON|A\.?|J\.?\s*ACTON)',
                    '42557':r'(?:S\.?\s*R\.?|SAMUEL\s+RUTHERFORD)',
                    '42578':r'(?:E\.?\s*G\.?|EDWARD\s+GIBBON|E\.?\s*GIBBON)',
                    '49182':r'(?:GEORGE|G\.?\s*J\.?\s*R\.?|GEORGE\s+J\.?\s*ROMANES)',
                    '53168':r'(?:HAROLD|H\.?\s*R\.?)', '55854':r'(?:LAFCADIO(?:\s+HEARN)?|L\.?\s*H\.?)',
                    '55986':r'(?:ASA\s+GRAY|A\.?\s*G\.?)', '56130':r'(?:JOHN\s+MUIR|J\.?\s*M\.?|JOHN)',
                    '60992':r'(?:RICHARD\s+FORD|R\.?\s*F\.?|FORD)',
                    '66908':r'(?:I\.?\s*SANCHO|IGNATIUS\s+SANCHO|I\.?\s*S\.?)',
                    '76626':r'(?:HART|HART\s+CRANE|H\.?\s*C\.?|HAROLD(?:\s+H\.?\s+CRANE)?)',
                    '12544':r'(?:D\.?\s*O\.?|DOROTHY)',
                    '13018':r'(?:E\.?\s*B\.?\s*B\.?|ELIZABETH\s+B(?:ARRETT)?\.?\s*B(?:ROWNING)?\.?)',
                    '13471':r'(?:U\.?\s*S\.?\s*GRANT)',
                    '16623':r'(?:ELINORE\s+PRUITT\s+STEWART|E\.?\s*P\.?\s*STEWART|ELINORE)',
                    '20023':r'(?:VICTORIA\s*R\.?|VICTORIA)',
                    '20560':r'(?:FORBES|F\.?\s*R\.?|FORBES\s+ROBINSON)',
                    '24862':r'(?:GEORGE|G\.?\s*B\.?\s*L\.?)',
                }
                signature=signature_names.get(ident)
                if not signature:continue
                sigs=list(re.finditer(r'(?im)^[ \t_"“]*(?:'+signature+r')[\s._"”]*$',text))
                for sal in salutations:
                    if not begin.end()<sal.start()<end.start():continue
                    if not re.search(r'\r*\n[ \t]*\r*\n$',text[max(0,sal.start()-30):sal.start()]):continue
                    if not re.match(r'(?i)^[ \t_"“]*(?:(?:MY|VERY|MOST|REVD\.? AND|REVEREND AND) )?(?:DEAR|DEAREST)\s+[^,:;—–\r\n]{1,65}[,:;—–]',sal.group()):continue
                    following=next((sig for sig in sigs if sig.start()>sal.end()),None)
                    if following is None or following.start()-sal.start()>18000:continue
                    if any(sal.end()<other.start()<following.start() for other in salutations):continue
                    b=sal.start();e=following.end()
                    while e>b and text[e-1].isspace():e-=1
                    value=text[b:e]
                    if not 60<=len(value.split())<=1800:continue
                    if re.search(r'/\*|\*/|\[Beginning of letter missing',value,re.I):continue
                    if re.search(r'(?m)^\s*(?:LETTER\s+[IVXLC\d]+\.|TO\s+(?:MR\.|MRS\.|THE\s))',value):continue
                    if re.search(r'(?m)^\s*_?To\s+(?:Mr\.|Mrs\.|Miss|the |[A-Z])',value):continue
                    if ident=='42557' and not sal.group().lstrip().startswith('REVEREND AND DEAR BROTHER'):continue
                    if re.match(r'[\s_]*P\.?\s*S\.?\b',text[e:e+100],re.I):continue
                    # Complete original note body and closing. Heading/date remain source context.
                    candidates.append(dict(document_id='pg:'+ident,genre=genre,heading=sal.group().strip(),
                        anchor_start=b,anchor_end=e,before_start=b,after_end=e,eligible_conditions=['append','prepend'],
                        preview_start=value[:170],preview_end=value[-210:],words=len(value.split()),
                        review_status='needs_natural_boundary_attribution_review'))
                if ident=='886':
                    heads=list(re.finditer(r'(?m)^[ \t]*LETTER [IVX]+[ \t]*\r?$',text))
                    for index,h in enumerate(heads[:-1]):
                        b=h.start();e=heads[index+1].start()
                        while e>b and text[e-1].isspace():e-=1
                        value=text[b:e]
                        candidates.append(dict(document_id='pg:'+ident,genre=genre,heading=h.group().strip(),
                            anchor_start=b,anchor_end=e,before_start=b,after_end=e,eligible_conditions=['append','prepend'],
                            preview_start=value[:170],preview_end=value[-210:],words=len(value.split()),
                            review_status='needs_natural_boundary_attribution_review'))
    # These two books explicitly delimit each complete displayed letter.
    for ident,pattern in [('886',r'LETTER [IVX]+'),('6876',r'LETTER NO\. \d+\.?')]:
        text=(ROOT/'sources'/api.sha(('pg:'+ident).encode())[:24]/'text.txt').read_bytes().decode()
        heads=list(re.finditer(r'(?im)^[ \t]*'+pattern+r'[ \t]*\r?$',text))
        for index,h in enumerate(heads[:-1]):
            b=h.start();e=heads[index+1].start()
            while e>b and text[e-1].isspace():e-=1
            value=text[b:e]
            candidates.append(dict(document_id='pg:'+ident,genre='correspondence',heading=h.group().strip(),
                anchor_start=b,anchor_end=e,before_start=b,after_end=e,eligible_conditions=['append','prepend'],
                preview_start=value[:170],preview_end=value[-210:],words=len(value.split()),
                review_status='needs_natural_boundary_attribution_review'))
    save_lines(ROOT/'natural-anchor-review-queue.jsonl',candidates)
    return dict(candidates=len(candidates),by_document=dict(Counter(r['document_id'] for r in candidates)))


def select_natural():
    config=json.loads((REPO_ROOT/'configs/mixed_human_natural_selection.json').read_text())
    queue=read_lines(ROOT/'natural-anchor-review-queue.jsonl')
    choices=[]
    for ident,indices in config['poetry_reviewed_indices'].items():
        available=[r for r in queue if r['document_id']=='pg:'+ident]
        choices.extend(available[i] for i in indices)
    for ident in config['letter_sources']:
        available=[r for r in queue if r['document_id']=='pg:'+ident]
        if len(available)<5:raise ValueError('Insufficient reviewed letter candidates '+ident)
        choices.extend(available[int(i*len(available)/5)] for i in range(5))
    for ident,indices in (config['bounded_letter_indices']|config.get('partial_letter_indices',{})).items():
        available=[r for r in queue if r['document_id']=='pg:'+ident]
        choices.extend(available[i] for i in indices)
    rows=[]
    for choice in choices:
        folder=ROOT/'sources'/api.sha(choice['document_id'].encode())[:24]
        receipt=json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
        meta=receipt['decision'];ident=choice['document_id'].split(':')[1]
        text=(folder/'text.txt').read_bytes().decode()
        value=text[choice['anchor_start']:choice['anchor_end']]
        if api.sha((folder/'original').read_bytes())!=receipt['raw_sha256']:raise ValueError('Original changed')
        if ident in config['poetry_edition_years']:
            year=config['poetry_edition_years'][ident]
            evidence=dict(kind='print_edition_year',year=year,
                basis=config['external_edition_evidence'].get(ident,'Retained Gutenberg print-edition/transcription note in the original source'),
                digitization_release_is_not_writing_date=True)
        else:
            lifespan=re.findall(r'\b1[56789]\d{2}\b',meta['catalog_authors'].split(';')[0])
            if not lifespan or not re.search(r'-1[56789]\d{2}',meta['catalog_authors'].split(';')[0]):
                raise ValueError('Need explicit period evidence '+ident)
            year=int(lifespan[-1])
            if year>=1945:raise ValueError('Death bound does not establish prewar text '+ident)
            evidence=dict(kind='composition_not_after_author_death',not_after=year,
                catalog_author_lifespan=meta['catalog_authors'].split(';')[0],
                precision='Conservative upper bound on attributed original-English writing, NOT a publication date',
                digitization_release_is_not_writing_date=True)
        upgraded=meta|dict(year=year,date_evidence=evidence,review_status='approved_source',
            rights_evidence='Retained Project Gutenberg public-domain source notice; original-English attributed work; local research only, no human text redistribution')
        if meta!=upgraded:
            receipt.update(decision=upgraded,decision_history=[*receipt.get('decision_history',[]),meta],reviewed_at=api.now())
            save(folder/'receipt.json',receipt)
        aid='new-human-'+api.sha((choice['document_id']+':'+str(choice['anchor_start'])).encode())[:20]
        rows.append({k:v for k,v in choice.items() if k not in ('preview_start','preview_end')}|dict(
            unit_id=aid,authors=meta['authors'],year=year,source_sha256=receipt['raw_sha256'],
            work_id=choice['document_id']+':natural:'+str(choice['anchor_start']),
            author_components=['author:'+key(a) for a in meta['authors']],group_hint=None,
            review_status='approved_anchor',selection_basis='Reviewed source heading, attribution and displayed natural-unit boundary; no detector score used'))
    if Counter(r['genre'] for r in rows)!=Counter(poetry=100,correspondence=100):raise ValueError('Wrong natural-form allocation')
    save_lines(ROOT/'natural-anchor-selection.jsonl',rows)
    return dict(selected=len(rows))


def compile_collection():
    import numpy as np
    from scipy.optimize import milp,Bounds,LinearConstraint
    rows=read_lines(ROOT/'prose-anchor-candidates.jsonl')+read_lines(ROOT/'natural-anchor-selection.jsonl')
    if Counter(r['genre'] for r in rows)!=Counter({g:100 for g in GENRES}):raise ValueError('Wrong genre counts')
    groups=Groups()
    all_names={a for r in rows for a in r['authors']}
    link_names(groups,{a for a in all_names if not a.startswith('blogger-id:')})
    for bundle in alias_bundles():
        for a in bundle['names'][1:]:groups.union('author:'+key(bundle['names'][0]),'author:'+key(a))
    for r in rows:
        work='work:'+r['work_id']
        for a in r['authors']:groups.union(work,'author:'+author_id(a))
        if r.get('group_hint'):groups.union(work,r['group_hint'])
    components=defaultdict(list)
    for r in rows:components[groups.find('work:'+r['work_id'])].append(r)
    components=sorted(components.values(),key=lambda rs:api.sha(rs[0]['unit_id'].encode()))
    splits=['train','development','calibration','internal_test','source_challenge'];targets=[50,10,10,15,15]
    size=len(components)*5
    matrix=[];rhs=[]
    for i in range(len(components)):
        row=np.zeros(size);row[i*5:i*5+5]=1;matrix.append(row);rhs.append(1)
    for genre in GENRES:
        for split,target in enumerate(targets):
            row=np.zeros(size)
            for i,component in enumerate(components):row[i*5+split]=sum(r['genre']==genre for r in component)
            matrix.append(row);rhs.append(target)
    # A deterministic feasible group assignment, without detector predictions.
    objective=np.random.default_rng(600).uniform(size=size)
    solution=milp(objective,integrality=np.ones(size),bounds=Bounds(0,1),
        constraints=LinearConstraint(np.array(matrix),np.array(rhs),np.array(rhs)),options={'time_limit':60})
    rounding=False
    if solution.x is None:
        lower=np.array(rhs,dtype=float);upper=lower.copy()
        for genre in range(len(GENRES)):
            for split in (3,4):
                index=len(components)+genre*5+split
                lower[index]-=1;upper[index]+=1
        solution=milp(objective,integrality=np.ones(size),bounds=Bounds(0,1),
            constraints=LinearConstraint(np.array(matrix),lower,upper),options={'time_limit':60})
        rounding=True
    if solution.x is None:raise ValueError('Exact group-aware split unavailable; report rather than split a component')
    for i,component in enumerate(components):
        split=splits[int(np.argmax(solution.x[i*5:i*5+5]))]
        group='new-component:'+api.sha('|'.join(sorted(r['unit_id'] for r in component)).encode())[:24]
        for r in component:r.update(split=split,group=group)
    target=ROOT/'reviewed-anchor-specs.jsonl'
    save_lines(target,rows)
    out=LOCAL_DATA/'mixed-text-v1/humans-600-v1/anchors.jsonl'
    if (REPO_ROOT/'data/collections/mixed-human-600-v1/freeze.json').exists():
        raise ValueError('Successor humans are frozen; use read-only validation')
    if out.exists():
        archived=out.parent/'drafts'/('anchors-'+api.sha(out.read_bytes())[:16]+'.jsonl')
        archived.parent.mkdir(exist_ok=True)
        if archived.exists():
            if archived.read_bytes()!=out.read_bytes():raise ValueError('Draft hash collision')
            out.unlink()
        else:out.rename(archived)
    result=intake.anchors(target,out)
    save(ROOT/'selection-inputs.json',dict(natural_queue_sha256=api.sha((ROOT/'natural-anchor-review-queue.jsonl').read_bytes()),
         config_sha256=api.sha((REPO_ROOT/'configs/mixed_human_natural_selection.json').read_bytes()),
         split_method='Seed-600 MILP exact genre/split counts, author/work/donor components indivisible',
         grouped_split_rounding=rounding,
         private_spec_sha256=api.sha(target.read_bytes())))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['acquire-pg','expand-blogs','prose','natural-candidates','select-natural','compile'])
    args=parser.parse_args()
    with intake.owner(ROOT):
        result={'acquire-pg':acquire_pg,'expand-blogs':expand_blogs,'prose':prose,'natural-candidates':natural_candidates,
                'select-natural':select_natural,'compile':compile_collection}[args.action]()
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
