"""Reconstruct private candidate units for the agreed collection; never auto-freeze.

All text is private. Public metadata and a freeze are separate, audited outputs.
Selection never evaluates a detector or starts model inference/training.
"""
import argparse
import csv
import hashlib
import html
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from prose_detector.common.paths import REPO_ROOT, STUDY_ROOT, LOCAL_DATA
from prose_detector.common.storage import check
from prose_detector.common.author_identity import key as author_key, link_names
from prose_detector.corpus.build_corpus_v3 import Groups
from prose_detector.corpus.select_bnc_passages import segments
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants

VERSION = 'fixed-human-1000-v1'
GENRES = ('fiction','essays_reviews_memoir_personal_narrative','journalism_reportage','expository','poetry','correspondence')
QUOTAS = {
 'fiction': {'bnc':196,'gutenberg-postwar':20,'gutenberg-historical':30,'hosted-novels':4},
 GENRES[1]: {'bnc':67,'pdr':59,'blog-authorship':84,'gutenberg-historical':40},
 GENRES[2]: {'oanc-slate':168,'bnc-today':12,'gutenberg-historical':20},
 'expository': {'bnc':23,'oanc-expository':67,'gutenberg-historical':10},
 'poetry': {'bnc':70,'gutenberg-historical':30},
 'correspondence': {'bnc':30,'oanc-icic':20,'gutenberg-shoghi-letters':5,'gutenberg-historical':45},
}
SPLITS = dict(zip(GENRES,[(150,25,25,46,4),(100,20,20,26,84),(120,20,20,28,12),(50,15,15,20,0),(35,10,10,15,30),(45,10,10,15,20)]))
SPLIT_NAMES = ('train','development','calibration','internal_test','source_challenge')

def sha(value):
    return hashlib.sha256(value if isinstance(value,bytes) else value.encode('utf-8')).hexdigest()

def jl(path):
    return [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]

def save_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def write_jl(path, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')

def norm(text):return ' '.join(text.split())

def year_values(value):
    return sorted({int(x) for x in re.findall(r'(?<!\d)(?:1[5-9]\d{2}|20\d{2})(?!\d)',json.dumps(value,ensure_ascii=False))})

def locator_path(path):
    path=Path(path).resolve()
    for prefix,base in [('study://',STUDY_ROOT),('private://',LOCAL_DATA),('historical://',Path('/local/telltale/library/historical'))]:
        if path.is_relative_to(base.resolve()):return prefix+path.relative_to(base.resolve()).as_posix()
    raise ValueError('Unregistered private storage root: '+str(path))

def resolve_path(value):
    for prefix,base in [('study://',STUDY_ROOT),('private://',LOCAL_DATA),('historical://',Path('/local/telltale/library/historical'))]:
        if value.startswith(prefix):return base/value[len(prefix):]
    raise ValueError(value)

def clean_authors(names):
    return sorted({(n['name'] if isinstance(n,dict) else n).strip() for n in names if (n.get('name') if isinstance(n,dict) else n)})

def render_bnc_poem(div):
    """Keep encoded verse lines and stanza groups, excluding XML indentation."""
    def verse(node):
        blocks=[];lines=[]
        for child in node:
            if child.tag=='l':lines.append(''.join(child.itertext()).strip())
            elif child.tag=='lg':
                if lines:blocks.append('\n'.join(lines));lines=[]
                nested=verse(child)
                if nested:blocks.append(nested)
        if lines:blocks.append('\n'.join(lines))
        return '\n\n'.join(blocks)
    return norm(''.join(div.find('head').itertext()))+'\n\n'+verse(div)

class Builder:
    def __init__(self,out):
        if (REPO_ROOT/'data/collections'/VERSION/'freeze.json').exists():
            raise RuntimeError('Collection is frozen; use the read-only verifier, not a new selection')
        self.out=out; self.rows=[]; self.rejects=[]; self.seen=set()
        self.bnc=jl(STUDY_ROOT/'corpus/bnc/document-inventory.jsonl')
        self.bnc_by_id={r['document_id']:r for r in self.bnc}
        self.oanc=jl(STUDY_ROOT/'corpus/oanc/metadata-inventory.jsonl')
        self.oanc_by_id={r['document_id']:r for r in self.oanc}
        self.zip=zipfile.ZipFile(STUDY_ROOT/'corpus/bnc/2554.zip')
        self.old=jl(REPO_ROOT/'data/usage/length-v1-humans.jsonl')
        generations=jl(REPO_ROOT/'data/usage/length-v1-generations.jsonl')
        complete=Counter(r['parent_excerpt_id'] for r in generations if r['outcome']=='prose_candidate')
        self.old_clean={r['document_id']:r for r in self.old if not r['source_quarantined'] and complete[r['excerpt_id']]==6}
        self.old_parent={}
        for f in ['bnc-length-candidates.jsonl','nonbnc-length-candidates.jsonl','essay-length-candidates-v2.jsonl']:
            for r in jl(STUDY_ROOT/'experiments/length-v1'/f):self.old_parent[r['document_id']]=r
        self.prior_names=set();self.prior_docs=set()
        for f in ['contemporary-v1/human-manifest.json','generalization-v2/frozen-manifest.json']:
            for r in json.loads((STUDY_ROOT/'experiments'/f).read_text(encoding='utf-8')):
                self.prior_docs.add(r['document_id'])
                self.prior_names.update(author_key(a) for a in r.get('author_ids',[]) if a.strip())

    def reject(self,source,doc,reason):self.rejects.append({'source':source,'document_id':doc,'reason':reason})

    def add(self,*,source,cell,genre,title,authors,document,path,raw,locator,text,date_evidence,period,genre_evidence,publication=None,work=None,required_split=None,extra=None):
        natural=genre in {'poetry','correspondence'}
        if not text.strip() or '\ufffd' in text or '\x00' in text:
            self.reject(source,document,'empty or encoding replacement');return
        if re.search(r'https?://|www\.|PROJECT GUTENBERG|Transcriber.s Note|all rights reserved|<\s*/?\s*(?:p|div|span)\b',text,re.I):
            self.reject(source,document,'source boilerplate, URL or raw HTML in selected unit');return
        variants=[] if natural else approximate_variants(norm(text),require_long_source=True)
        if not natural and (not variants or not 900<=variants[-1]['actual_words']<=1100):
            self.reject(source,document,'no approximately 1000-word sentence-aligned view');return
        identity=source+'|'+document+'|'+json.dumps(locator,sort_keys=True)
        rid='human-'+sha(identity)[:20]
        if rid in self.seen:return
        self.seen.add(rid)
        names=clean_authors(authors)
        row={'schema_version':1,'excerpt_id':rid,'collection_id':VERSION,'source_id':source,'allocation_cell':cell,'genre':genre,
             'document_id':document,'work_id':work or document,'title':title,'authors':names,
             'publication':publication or title,'period':period,'date_evidence':date_evidence,'genre_evidence':genre_evidence,
             'source_artifact':locator_path(path),'source_sha256':sha(raw),'locator':locator,
             'text':text,'text_sha256':sha(text),'word_count':len(text.split()),'variants':variants,
             'transformation':'Exact source extraction; XML token/line reconstruction or HTML text extraction where specified; whitespace normalization only for prose views; no OCR repair or rewriting',
             'required_split':required_split,'prior_pilot_overlap':document in self.prior_docs or any(author_key(a) in self.prior_names for a in names),
             'old_candidate_id':self.old_clean.get(document,{}).get('excerpt_id'),
             'validation':{'source_hash_verified':True,'source_locator_reconstruction':'pending_independent_validator','date_evidence_kind':'source-specific metadata or recorded text evidence','genre_basis':'explicit source classification or work/unit review','exhaustive_manual_reading':False},
             'training_ready':False,'used_for_training':False}
        row.update(extra or {})
        self.rows.append(row)

    def bnc_units(self):
        from prose_detector.corpus.select_memoir_passages import WORKS
        approved_memoirs=set(WORKS)
        # Explicit additional work-level classifications are supplied in the
        # tracked selection decisions, never inferred from the biography label.
        decisions=json.loads((REPO_ROOT/'configs/collection_work_decisions.json').read_text(encoding='utf-8'))
        approved_memoirs.update(decisions.get('bnc_essay_works',{}))
        for meta in sorted(self.bnc,key=lambda m:(m['document_id'] not in self.old_clean,sha(m['document_id']+VERSION))):
            classes=meta['classifications'];doc=meta['document_id'];code=doc.split(':')[-1]
            if not meta['written']:continue
            if 'W fict prose' in classes:genre='fiction'
            elif code in approved_memoirs:genre=GENRES[1]
            elif any(c.startswith('W nonAc:') for c in classes):genre='expository'
            elif 'W fict poetry' in classes:genre='poetry'
            elif any(c.startswith('W letters') or c=='W email' for c in classes):genre='correspondence'
            elif any(c.startswith('W newsp') for c in classes) and any('today' in t.casefold() for t in meta['titles']):genre=GENRES[2]
            else:continue
            ys=year_values(meta['creation'])
            if not ys:ys=year_values(meta['date_evidence'])
            if not ys or min(ys)<1945 or max(ys)>2021:
                self.reject('bnc',doc,'missing/postwar-incompatible date metadata');continue
            raw=self.zip.read(meta['archive_member'])
            if sha(raw)!=meta['raw_sha256']:raise ValueError('BNC hash mismatch '+doc)
            root=ET.fromstring(raw).find('wtext')
            names=clean_authors(meta['authors'])
            base={'source':'bnc','cell':'bnc-today' if genre==GENRES[2] else 'bnc','genre':genre,
                  'title':'; '.join(meta['titles']),'authors':names,'document':doc,
                  'path':STUDY_ROOT/'corpus/bnc/2554.zip','raw':raw,
                  'date_evidence':{'creation':meta['creation'],'bibliographic':meta['date_evidence'],'interpretation':'BNC source creation/edition metadata; original-first-publication precision not independently asserted'},
                  'period':'postwar','genre_evidence':{'bnc_classifications':classes,'work_decision':WORKS.get(code) or decisions.get('bnc_essay_works',{}).get(code)},
                  'publication':'; '.join(meta['titles']),
                  'required_split':'source_challenge' if genre==GENRES[2] else None,
                  'extra':{'rights_reference':'https://www.natcorp.ox.ac.uk/','source_member_sha256':sha(raw),'source_container_hash_scope':'member','bnc_author_ids':[a['id'] for a in meta['authors'] if a.get('id')]}}
            if genre=='poetry':
                if len(names)!=1:continue # no per-poem attribution invented for anthologies
                for i,div in enumerate(root.iter('div')):
                    if any(n.tag=='div' for n in list(div.iter())[1:]):continue
                    if any(n.tag in {'gap','unclear','trunc','quote','bibl','note'} for n in div.iter()):continue
                    lines=list(div.iter('l'));head=div.find('head')
                    if head is None or len(lines)<3 or len(list(div.iter('w')))<40:continue
                    heading=norm(''.join(head.itertext()))
                    if not heading or re.fullmatch('[IVXLCDMivxlcdm0-9. ]+',heading):continue
                    text=render_bnc_poem(div)
                    self.add(**base,locator={'kind':'bnc_poem','archive_member':meta['archive_member'],'div_index':i,'heading':heading},text=text)
            elif genre=='correspondence':
                divs=list(root.iter('div'))
                for i,div in enumerate(divs):
                    if div.get('level')!='1' or any(n.tag in {'gap','unclear','trunc','quote'} for n in div.iter()):continue
                    text=norm(''.join(div.itertext()))
                    if not 40<=len(text.split())<=1600:continue
                    if 'W email' in classes:
                        if not text.startswith('From:') or not re.search(r'\bSubject:',text):continue
                        if re.search(r'\bwrote:|\b[<>]\b|^>',text,re.M):continue
                    elif not re.search(r'\bDear\b',text):continue
                    self.add(**base,locator={'kind':'bnc_letter','archive_member':meta['archive_member'],'div_index':i},text=text,
                             )
            else:
                if not names and genre!=GENRES[2]:continue
                if any('bookworm' in t.casefold() for t in meta['titles']):continue
                if genre==GENRES[2]:
                    units=[(i,d) for i,d in enumerate(root.iter('div')) if not any(x.tag=='div' for x in list(d.iter())[1:])]
                else:units=[(None,root)]
                for div_i,unit in units:
                    eligible=[s for s in segments(unit) if sum(len(t.split()) for _,t in s)>=1000]
                    for seg_i,segment in enumerate(eligible[:3]):
                        for fraction in (0,.5):
                            start=int(len(segment)*fraction)
                            chosen=[];words=0
                            for sid,text in segment[start:]:
                                chosen.append((sid,text));words+=len(text.split())
                                if words>=1050:break
                            if words<1000:continue
                            text=' '.join(t for _,t in chosen)
                            self.add(**base,locator={'kind':'bnc_sentences','archive_member':meta['archive_member'],'div_index':div_i,
                                     'sentence_ids':[s for s,_ in chosen]},text=text)

    def existing_nonbnc(self):
        views={r['document_id']:r for r in jl(LOCAL_DATA/'excerpts/length-v1-humans.jsonl')}
        for doc,old in self.old_clean.items():
            if old['source_id'] not in {'oanc','pdr'}:continue
            parent=self.old_parent[doc];view=views[doc]
            genre=old['genre_reviewed']
            genre={'journalism':GENRES[2],'essays_reviews_memoir':GENRES[1]}.get(genre,genre)
            if genre not in GENRES:continue
            if old['source_id']=='oanc' and genre==GENRES[1]:continue
            path=Path(parent['source_path']);raw=path.read_bytes()
            if sha(raw)!=parent['source_sha256']:raise ValueError('parent source hash mismatch')
            text=view['variants'][-1]['text']
            loc={'kind':'prior_length_view','parent_artifact':locator_path(STUDY_ROOT/'experiments/length-v1'/view['parent_artifact']),
                 'parent_artifact_sha256':view['parent_artifact_sha256'],'document_id':doc,'parent_text_sha256':view['parent_text_sha256'],
                 'view_offsets':view['variants'][-1]['segment_text_offsets'],
                 'source_coordinates':old['coordinates']}
            if old['source_id']=='pdr':cell='pdr'
            elif genre==GENRES[2]:cell='oanc-slate'
            else:cell='oanc-expository'
            self.add(source=old['source_id'],cell=cell,genre=genre,title=parent.get('publication',doc),authors=parent['authors'],document=doc,
                     path=path,raw=raw,locator=loc,text=text,date_evidence=parent['date_evidence'],period='postwar',
                     genre_evidence={'previous_reviewed_genre':old['genre_reviewed'],'old_candidate_id':old['excerpt_id']},
                     publication=parent.get('publication'),extra={'existing_exact_view_sha256':sha(text),'prior_length_view_hash_preserved':True})

    def extra_slate(self):
        for meta in sorted(self.oanc,key=lambda r:sha(r['document_id']+VERSION)):
            if '/slate/' not in meta['archive_member'] or meta['document_id'] in self.old_clean or not meta.get('authors'):continue
            path=Path(meta['raw_path']);raw=path.read_bytes()
            if sha(raw)!=meta['raw_sha256']:raise ValueError('OANC hash mismatch')
            text=raw.decode('utf-8-sig');spans=prose_spans(text,limit=1)
            for a,b in spans:
                self.add(source='oanc',cell='oanc-slate',genre=GENRES[2],title='; '.join(meta['titles']),authors=meta['authors'],
                         document=meta['document_id'],path=path,raw=raw,locator={'kind':'decoded_chars','encoding':'utf-8-sig','offsets':[a,b]},
                         text=text[a:b],date_evidence={'distributed_dates':meta['publication_dates'],'note':'2005 is the corpus release date; embedded article date retained separately'},period='postwar',
                         genre_evidence={'collection':'OANC/Slate','subjects':meta.get('subjects')},publication='OANC/Slate')

    def blogs(self):
        path=STUDY_ROOT/'source-feasibility-20261205/blogtext-prefix.csv.part';raw=path.read_bytes()
        csv.field_size_limit(2**24)
        reader=csv.DictReader(io.StringIO(raw.decode('utf-8')),strict=True)
        try:
            for i,row in enumerate(reader,1):
                text=row.get('text','');author=row.get('id');ys=year_values(row.get('date'))
                if not author or len(text.split())<1050 or not ys or not (1945<=min(ys)<=max(ys)<=2021):continue
                # Reposts/large quoted blocks are excluded by an explicit local
                # source review, not by detector scores.
                if re.search(r'\b(?:forwarded message|original message|lyrics|reposted|reprinted|copyright|posted by someone|from the associated press)\b',text,re.I):continue
                for a,b in sentence_spans(text,limit=1):
                    self.add(source='blog-authorship',cell='blog-authorship',genre=GENRES[1],title='Blog post '+row['date'],authors=['blogger-id:'+author],
                             document='blog-prefix-row:'+str(i),path=path,raw=raw,
                             locator={'kind':'csv_record_chars','record_number_1based':i,'field':'text','offsets':[a,b]},text=text[a:b],
                             date_evidence={'post_date':row['date'],'corpus_original_year':2004},period='postwar',
                             genre_evidence={'form':'dated personal blog post','review':'length, explicit repost/quotation cues screened; semantic review recorded separately'},
                             publication='Blog Authorship Corpus',required_split='source_challenge',
                             extra={'rights_reference':'https://u.cs.biu.ac.il/~koppel/BlogCorpus.htm','author_id':author})
        except csv.Error:
            self.reject('blog-authorship','last-partial-csv-record','incomplete last record excluded')

    def icic(self):
        for m in sorted(self.oanc,key=lambda r:sha(r['document_id']+VERSION)):
            if '/icic/' not in m['archive_member']:continue
            path=Path(m['raw_path']);raw=path.read_bytes()
            if sha(raw)!=m['raw_sha256']:raise ValueError('ICIC hash mismatch')
            text=raw.decode('utf-8-sig')
            if not 60<=len(text.split())<=2500:continue
            if re.search(r'FIELD\s*\(|\ufffd|https?://',text,re.I):continue
            if len(re.findall(r'\bDear\b',text))!=1:continue
            self.add(source='oanc-icic',cell='oanc-icic',genre='correspondence',title='ICIC letter '+Path(m['archive_member']).stem,
                     authors=[],document=m['document_id'],path=path,raw=raw,locator={'kind':'decoded_chars','encoding':'utf-8-sig','offsets':[0,len(text)]},
                     text=text,date_evidence={'distributed_dates':m['publication_dates'],'note':'1990s ICIC collection; corpus release years are not original letter dates'},period='postwar',
                     genre_evidence={'collection':'ICIC professional/fundraising letters','complete_distributed_file':True},publication='OANC-ICIC',required_split='source_challenge',
                     extra={'anonymous_group':'source:oanc-icic','writer_identity':'unresolved; no claim of independent named writers'})

    def pg_postwar(self):
        for m in json.loads((STUDY_ROOT/'corpus/expansion-v1/screened-manifest.json').read_text(encoding='utf-8')):
            if m.get('date_screen')!='postwar_source_note':continue
            path=Path(m['raw_path']);raw=path.read_bytes()
            if sha(raw)!=m['raw_sha256']:raise ValueError('PG intake hash mismatch')
            text=raw.decode('utf-8-sig')
            for a,b in prose_spans(text,limit=2):
                author=re.split(r',\s*\d{4}',m['author'])[0]
                self.add(source='gutenberg-postwar',cell='gutenberg-postwar',genre='fiction',title=m['title'],authors=[author],document='pg:'+m['id'],
                         path=path,raw=raw,locator={'kind':'decoded_chars','encoding':'utf-8-sig','offsets':[a,b]},text=text[a:b],
                         date_evidence={'source_note_years':m['source_note_years'],'evidence_receipt':locator_path(STUDY_ROOT/'corpus/expansion-v1/screened-manifest.json'),
                                        'interpretation':'original magazine/book date in supplied source note; ebook release ignored'},period='postwar',
                         genre_evidence={'catalog_subjects':m['catalog']['Subjects'],'source_form':'fiction text'},
                         extra={'source_reference':'https://www.gutenberg.org/ebooks/'+m['id']})

    def finish(self):
        write_jl(self.out/'candidates.private.jsonl',self.rows)
        write_jl(self.out/'candidate-rejections.private.jsonl',self.rejects)
        summary={'status':'candidate_pool_not_frozen','candidate_counts':dict(Counter(r['genre']+'|'+r['allocation_cell'] for r in self.rows)),
                 'rejections':dict(Counter(r['reason'] for r in self.rejects)), 'total_candidates':len(self.rows)}
        save_json(self.out/'candidate-summary.json',summary)
        print(json.dumps(summary,indent=2))

def prose_spans(text,limit=2):
    """Contiguous prose paragraphs; headings/TOCs/notes are hard boundaries."""
    lo=0;hi=len(text)
    start=re.search(r'\*\*\* START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*',text,re.I)
    end=re.search(r'\*\*\* END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK',text,re.I)
    if start:lo=start.end()
    if end:hi=end.start()
    paras=list(re.finditer(r'\S[\s\S]*?(?=\r?\n[ \t]*\r?\n|\Z)',text[lo:hi]))
    runs=[];run=[]
    for p in paras:
        s=p.group();words=s.split()
        terminal=bool(re.search(r'[.!?][\u201d\u2019\'\"\)\]]*\s*$',s))
        dialogue=bool(re.match(r'^[\u201c\u2018\"\']',s))
        heading=len(words)<12 and not terminal and not dialogue
        bad=heading or not re.search('[A-Za-z]',s) or re.search(r'\[Illustration|\[Footnote|Transcriber|\bCONTENTS\b|_{4,}|\ufffd',s,re.I)
        if bad:
            if run:runs.append(run);run=[]
        else:run.append((lo+p.start(),lo+p.end()))
    if run:runs.append(run)
    result=[]
    # Prefer body content after the first 5% to avoid unsigned introductions.
    for run in runs:
        if run[0][0]<lo+(hi-lo)*.05 and len(text[run[0][0]:run[-1][1]].split())<1500:continue
        for ix in (0,len(run)//2):
            a=run[ix][0]
            for _,b in run[ix:]:
                if len(text[a:b].split())>=1050:
                    result.append((a,b));break
            if len(result)>=limit:return result
    return result

def historical_pool(builder):
    root=Path('/local/telltale/library/historical/raw/gutenberg')
    with (root/'metadata.csv').open(encoding='utf-8-sig',newline='') as f:catalog={r['id']:r for r in csv.DictReader(f)}
    decisions=json.loads((REPO_ROOT/'configs/collection_work_decisions.json').read_text(encoding='utf-8'))
    sets=decisions['historical_prose_works']
    for genre,ids in sets.items():
        for id in ids:
            if id not in catalog:continue
            m=catalog[id];path=root/'en'/(id+'.txt')
            if not path.exists():continue
            raw=path.read_bytes();text=raw.decode('utf-8-sig')
            authors=[re.split(r',\s*(?:\d|approximately)',a)[0] for a in m['authors'].split(';') if not re.search(r'\[(?:Editor|Illustrator|Compiler|Author of introduction)',a)]
            years=year_values(text[:8000])
            before=[y for y in years if y<1945]
            if '[Translator]' in m['authors']:
                builder.reject('gutenberg-historical','pg:'+id,'translation edition not selected for this collection');continue
            evidence={'catalog_author_lifespan':m['authors'],'catalog_author_death_year':m['death_year'],
                      'front_matter_pre1945_years':before,'work_review':decisions['historical_prose_reason'][genre],
                      'edition_note':'Exact retained raw file; title-page year retained when present. Original-English author text selected, no translated editions. Ebook release year not used.'}
            for a,b in prose_spans(text,limit=8):
                if a<len(text)*.05:continue
                builder.add(source='gutenberg-historical',cell='gutenberg-historical',genre=genre,title=m['title'],authors=authors,
                            document='pg:'+id,path=path,raw=raw,locator={'kind':'decoded_chars','encoding':'utf-8-sig','offsets':[a,b]},
                            text=text[a:b],date_evidence=evidence,period='prewar',genre_evidence={'catalog_subjects':m['subjects'],'explicit_work_decision':decisions['historical_prose_reason'][genre]},
                            extra={'source_reference':'https://www.gutenberg.org/ebooks/'+id})

def natural_historical_pool(builder):
    root=Path('/local/telltale/library/historical/raw/gutenberg')
    with (root/'metadata.csv').open(encoding='utf-8-sig',newline='') as f:catalog={r['id']:r for r in csv.DictReader(f)}
    config=json.loads((REPO_ROOT/'configs/collection_work_decisions.json').read_text(encoding='utf-8'))
    for spec in config['historical_natural_works']:
        id=spec['pg_id'];m=catalog[id];path=root/'en'/(id+'.txt');raw=path.read_bytes();text=raw.decode('utf-8-sig')
        pattern=spec['boundary_regex'].replace('$',r'\r?$');matches=list(re.finditer(pattern,text,re.M))
        for i,match in enumerate(matches[:-1]):
            a=match.start();b=matches[i+1].start()
            if a<spec.get('minimum_offset',0):continue
            if b>spec.get('maximum_offset',len(text)):continue
            if spec.get('start_at_literal'):
                a+=text[a:b].index(spec['start_at_literal'])
            unit=text[a:b].rstrip();b=a+len(unit)
            if not spec['min_words']<=len(unit.split())<=spec['max_words']:continue
            if spec.get('require_year') and not any(y<1945 for y in year_values(unit[:400])):continue
            if spec.get('require_greeting') and not re.search(r'\bDear\b|\bDEAR\b|\bMY DEAR\b',unit[:900]):continue
            if re.search(r'\[(?:\d+|Illustration|Footnote)|Transcriber|\ufffd',unit,re.I):continue
            if spec.get('reject_pattern') and re.search(spec['reject_pattern'],unit):continue
            if spec['genre']=='correspondence' and len(re.findall(r'(?im)^TO [A-Z]|^To [A-Z]',unit))>1:continue
            builder.add(source='gutenberg-historical',cell='gutenberg-historical',genre=spec['genre'],title=m['title']+' / '+norm(match.group()),
                        authors=[spec['author']],document='pg:'+id,path=path,raw=raw,
                        locator={'kind':'decoded_chars','encoding':'utf-8-sig','offsets':[a,b],'boundary_regex':pattern,'boundary_match_index':i},
                        text=unit,date_evidence={'author':spec['author'],'author_lifespan':m['authors'],'source_unit_years':year_values(unit[:400]),'edition_review':spec['date_review']},
                        period='prewar',genre_evidence={'form':'complete bounded poem' if spec['genre']=='poetry' else 'individual dated letter','boundary_review':spec['boundary_review']},
                        required_split='source_challenge' if spec['genre']=='poetry' else None,
                        extra={'source_reference':'https://www.gutenberg.org/ebooks/'+id,'natural_unit_author_verified_at_work_level':True})

def hosted_pool(builder):
    probes=STUDY_ROOT/'human-library-inventory-20261205-v2/acquisition-probes'
    works=[('doctorow-little-brother',STUDY_ROOT/'corpus/expansion-v1/raw/doctorow-little-brother.txt',['Cory Doctorow'],2008),
           ('stross-accelerando',probes/'stross-accelerando.html',['Charles Stross'],2005),
           ('stross-scratch-monkey',probes/'stross-scratch-yearzero.html',['Charles Stross'],1993),
           ('doctorow-stross-rotn',probes/'doctorow-stross-rotn.html',['Cory Doctorow','Charles Stross'],2012)]
    for source,path,authors,year in works:
        raw=path.read_bytes()
        try:text=raw.decode('utf-8-sig');encoding='utf-8-sig'
        except UnicodeDecodeError:text=raw.decode('cp1252');encoding='cp1252'
        if path.suffix=='.html':
            ps=html_paragraphs(text)
            clean=lambda s:norm(html.unescape(re.sub('<[^>]+>',' ',s)))
            paragraphs=[(i,p,clean(p.group())) for i,p in enumerate(ps) if len(clean(p.group()).split())>=3 and p.start()>len(text)*.05]
            for j in range(min(30,len(paragraphs))):
                chosen=[];count=0
                for i,p,plain in paragraphs[j:]:
                    if chosen and i!=chosen[-1][0]+1:break
                    chosen.append((i,p,plain));count+=len(plain.split())
                    if count>=1100:break
                if count<1000:continue
                body=' '.join(s for _,_,s in chosen)
                builder.add(source=source,cell='hosted-novels',genre='fiction',title=source,authors=authors,document=source,
                            path=path,raw=raw,locator={'kind':'html_paragraphs','encoding':encoding,'paragraph_indices':[i for i,_,_ in chosen],
                            'html_character_ranges':[[p.start(),p.end()] for _,p,_ in chosen]},text=body,
                            date_evidence={'work_year':year,'receipt_directory':'study://human-library-inventory-20261205-v2/acquisition-probes'},period='postwar',
                            genre_evidence={'work':'author-hosted novel','section':'contiguous paragraphs in main work'},required_split='source_challenge')
        else:
            for a,b in prose_spans(text,limit=10):
                if a<len(text)*.05:continue
                builder.add(source=source,cell='hosted-novels',genre='fiction',title='Little Brother',authors=authors,document=source,
                            path=path,raw=raw,locator={'kind':'decoded_chars','encoding':encoding,'offsets':[a,b]},text=text[a:b],
                            date_evidence={'work_year':year,'author_release_page':'https://craphound.com/littlebrother/download/'},period='postwar',
                            genre_evidence={'work':'author-hosted novel'},required_split='source_challenge')
    path=probes/'pg-19274-correspondence.txt';raw=path.read_bytes();text=raw.decode('utf-8-sig')
    matches=list(re.finditer(r'(?m)^LETTER OF [^\r\n]+',text))
    for m,n in zip(matches,matches[1:]):
        a=m.start();b=n.start();unit=text[a:b].rstrip();b=a+len(unit)
        if not re.match(r'LETTER OF [^\n]+\r?\n\r?\n',unit):continue
        ys=year_values(m.group())
        if not ys or not 1945<=min(ys)<=max(ys)<=2021 or len(unit.split())<50:continue
        builder.add(source='gutenberg-shoghi-letters',cell='gutenberg-shoghi-letters',genre='correspondence',title=m.group(),
                    authors=['Shoghi Effendi / secretarial collection'],document='pg:19274',path=path,raw=raw,
                    locator={'kind':'decoded_chars','encoding':'utf-8-sig','offsets':[a,b]},text=unit,
                    date_evidence={'letter_heading':m.group(),'writing_years':ys},period='postwar',
                    genre_evidence={'form':'complete dated letter including heading and signature','attribution':'joint conservative secretarial/collection group'},
                    extra={'rights_reference':'https://www.gutenberg.org/ebooks/19274','rights_conditions':'noncommercial; preserve exact text; retain copyright notice and source reference','rights_notice_source_artifact':locator_path(path)})

def sentence_spans(text,limit=1):
    """Sentence-aligned prefix windows for unsegmented blog prose."""
    words=list(re.finditer(r'\S+',text));result=[]
    for start in (0,40,100):
        while start and start<len(words) and not re.search(r'[.!?][\"\u201d\u2019\')]*$',words[start-1].group()):start+=1
        if start>=len(words):continue
        a=words[start].start()
        for end in range(min(len(words),start+1000),min(len(words),start+1100)):
            if re.search(r'[.!?][\"\u201d\u2019\')]*$',words[end-1].group()):
                result.append((a,words[end-1].end()));break
        if len(result)>=limit:break
    return result

def html_paragraphs(text):
    """Support explicit and historically valid omitted HTML closing P tags."""
    starts=list(re.finditer(r'<p\b[^>]*>',text,re.I))
    result=[]
    for i,start in enumerate(starts):
        stop=starts[i+1].start() if i+1<len(starts) else len(text)
        end=re.search(r'</p\s*>',text[start.end():stop],re.I)
        if end:stop=start.end()+end.end()
        # Match objects preserve exact source character offsets and group text.
        result.append(re.compile(r'[\s\S]*').match(text,start.start(),stop))
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    check(80*1024**2,'corpus')
    args.out.mkdir(parents=True,exist_ok=True)
    builder=Builder(args.out)
    for operation in [builder.bnc_units,builder.existing_nonbnc,builder.extra_slate,builder.blogs,builder.icic,builder.pg_postwar]:
        print('Building '+operation.__name__,flush=True);operation()
    historical_pool(builder);natural_historical_pool(builder);hosted_pool(builder)
    builder.finish()

if __name__=='__main__':main()
