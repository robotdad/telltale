"""Independently reconstruct selected sources and verify freeze requirements."""
import argparse
import csv
import html
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter,defaultdict
from pathlib import Path
from prose_detector.corpus.collect_fixed_plan import *
from prose_detector.corpus.select_fixed_collection import row_text,identity,group_rows,shingles,alias_map

class Reconstructor:
    def __init__(self):
        self.files={};self.archives={};self.parents={};self.csvs={}
    def read(self,path):
        path=Path(path)
        if path not in self.files:self.files[path]=path.read_bytes()
        return self.files[path]
    def xml(self,row,member):
        path=resolve_path(row['source_artifact'])
        if path not in self.archives:self.archives[path]=zipfile.ZipFile(path)
        raw=self.archives[path].read(member)
        if sha(raw)!=row['source_sha256']:raise ValueError('XML member hash mismatch')
        return ET.fromstring(raw).find('wtext')
    def bnc_sentences(self,root,ids):
        ss=[(sid,text) for seg in segments(root) for sid,text in seg]
        # Reject ambiguity instead of silently choosing a duplicate sentence ID.
        values=defaultdict(list)
        for sid,text in ss:values[sid].append(text)
        if any(len(values[sid])!=1 for sid in ids):raise ValueError('missing or ambiguous BNC sentence IDs')
        return ' '.join(values[sid][0] for sid in ids)
    def reconstruct(self,row):
        loc=row['locator'];kind=loc['kind']
        if kind.startswith('bnc_'):
            root=self.xml(row,loc['archive_member'])
            div=list(root.iter('div'))[loc['div_index']] if loc.get('div_index') is not None else root
            if kind=='bnc_sentences':return self.bnc_sentences(div,loc['sentence_ids'])
            if kind=='bnc_letter':return norm(''.join(div.itertext()))
            if kind=='bnc_poem':
                head=norm(''.join(div.find('head').itertext()))
                def stanza_text(node):
                    parts=[];pending=[]
                    for child in node:
                        if child.tag=='l':pending.append(''.join(child.itertext()).strip())
                        elif child.tag=='lg':
                            if pending:parts.append('\n'.join(pending));pending=[]
                            value=stanza_text(child)
                            if value:parts.append(value)
                    if pending:parts.append('\n'.join(pending))
                    return '\n\n'.join(parts)
                return head+'\n\n'+stanza_text(div)
            raise ValueError(kind)
        raw=self.read(resolve_path(row['source_artifact']))
        if sha(raw)!=row['source_sha256']:raise ValueError('raw source hash mismatch')
        if kind=='decoded_chars':
            text=raw.decode(loc['encoding']);a,b=loc['offsets']
            if not 0<=a<b<=len(text):raise ValueError('source offset out of range')
            return text[a:b]
        if kind=='html_paragraphs':
            source=raw.decode(loc['encoding'])
            return ' '.join(norm(html.unescape(re.sub('<[^>]+>',' ',source[a:b]))) for a,b in loc['html_character_ranges'])
        if kind=='csv_record_chars':
            path=row['source_artifact']
            if path not in self.csvs:
                csv.field_size_limit(2**24);reader=csv.DictReader(io.StringIO(raw.decode('utf-8')),strict=True);rows=[]
                try:
                    for r in reader:rows.append(r)
                except csv.Error:pass
                self.csvs[path]=rows
            record=self.csvs[path][loc['record_number_1based']-1]
            if record['id']!=row['author_id']:raise ValueError('blog author identifier mismatch')
            a,b=loc['offsets'];return record[loc['field']][a:b]
        if kind=='prior_length_view':
            path=resolve_path(loc['parent_artifact']);payload=self.read(path)
            if sha(payload)!=loc['parent_artifact_sha256']:raise ValueError('parent artifact hash mismatch')
            if path not in self.parents:self.parents[path]={r['document_id']:r for r in jl(path)}
            parent=self.parents[path][loc['document_id']]
            longest=parent['variants'][-1]
            if sha(longest['text'])!=loc['parent_text_sha256']:raise ValueError('parent text hash mismatch')
            if parent['source']=='PDR':
                extraction=json.loads(self.read(parent['extraction_file']).decode('utf-8'))
                paras={p['paragraph_id']:p for p in extraction['paragraphs']}
                chosen=[paras[i] for i in parent['segment_paragraph_ids']]
                for p in chosen:
                    if raw[p['raw_byte_start']:p['raw_byte_end']].decode(extraction['charset'])!=p['html']:raise ValueError('PDR raw byte reconstruction mismatch')
                    # Source HTML entity decoding/tag removal must reproduce the
                    # stored plain paragraph, including the recorded citation repair.
                    plain=norm(html.unescape(re.sub('<[^>]*>','',p['html'])))
                    if norm(p['text'])!=plain:raise ValueError('PDR paragraph transform mismatch')
                carrier=' '.join(p['text'] for p in chosen)
                a,b=longest['segment_text_offsets']
                if carrier[a:b]!=longest['text']:raise ValueError('PDR selected text reconstruction mismatch')
            else:
                source=raw.decode('utf-8-sig')
                a,b=longest['source_offsets_decoded_chars']
                if norm(source[a:b])!=longest['text']:raise ValueError('OANC parent source reconstruction mismatch')
            a,b=loc['view_offsets']
            return longest['text'][a:b]
        raise ValueError('unsupported locator '+kind)

def validate_sources(rows):
    reader=Reconstructor();records=[]
    for index,row in enumerate(rows):
        if index%100==0:print(json.dumps({'source_validation_started':index,'total':len(rows)}),flush=True)
        errors=[]
        try:
            text=reader.reconstruct(row)
            if text!=row['text'] or sha(text)!=row['text_sha256']:raise ValueError('selected source segment mismatch')
            for v in row['variants']:
                a,b=v['segment_text_offsets']
                if norm(text)[a:b]!=v['text'] or sha(v['text'])!=v['sha256']:raise ValueError('nested view text/hash mismatch')
            if row['variants'] and not 900<=row['variants'][-1]['actual_words']<=1100:raise ValueError('long view length outside agreed range')
            if not row['date_evidence']:raise ValueError('missing date evidence')
            if row['source_id'] in {'internet_archive','stross-toast'}:raise ValueError('excluded source')
        except Exception as error:errors.append(type(error).__name__+': '+str(error))
        records.append({'excerpt_id':row['excerpt_id'],'selected_text_sha256':sha(row_text(row)),'source_reconstruction_passed':not errors,'errors':errors})
    return records

def subset_sum(items,target):
    reachable={0:[]}
    for key,weight in items:
        for total,chosen in list(reachable.items())[::-1]:
            if total+weight<=target and total+weight not in reachable:reachable[total+weight]=chosen+[key]
        if target in reachable:return reachable[target]
    raise ValueError('Cannot satisfy grouped partition target '+str(target))

def assign_partitions(rows):
    # Historical pilot used these five authors, including Austen/Shelley test.
    # The later two pilot manifests supply additional consumed names/documents.
    prior=['Jane Austen','Mary Shelley','Bram Stoker','Charles Dickens','Herman Melville']
    prior_docs=set()
    for name in ['contemporary-v1/human-manifest.json','generalization-v2/frozen-manifest.json']:
        for record in json.loads((STUDY_ROOT/'experiments'/name).read_text(encoding='utf-8')):
            prior.extend(record.get('author_ids',[]));prior_docs.add(record['document_id'])
    aliases=alias_map(rows+[{'authors':prior}])
    blocked={aliases[identity(a)] for a in prior if a.strip() and identity(a) in aliases}
    for row in rows:
        row['prior_pilot_overlap']=row['document_id'] in prior_docs or any(aliases.get(identity(a)) in blocked for a in row['authors'])
    components=defaultdict(list)
    for r in rows:components[r['leakage_group']].append(r)
    assignments={}
    for group,rs in components.items():
        if any(r.get('required_split')=='source_challenge' for r in rs):
            if any(r['prior_pilot_overlap'] for r in rs):raise ValueError('prior pilot group in source challenge')
            assignments[group]='source_challenge'
        elif any(r['prior_pilot_overlap'] for r in rs) or len({r['genre'] for r in rs})>1:
            assignments[group]='train'
    for genre in GENRES:
        remaining={g:rs for g,rs in components.items() if g not in assignments and rs[0]['genre']==genre}
        for split,index in [('internal_test',3),('calibration',2),('development',1)]:
            target=SPLITS[genre][index]
            groups=sorted(remaining,key=lambda g:sha(g+split+VERSION))
            chosen=subset_sum([(g,len(remaining[g])) for g in groups],target)
            for g in chosen:assignments[g]=split;remaining.pop(g)
        for g in remaining:assignments[g]='train'
    for row in rows:row['split']=assignments[row['leakage_group']]
    counts=Counter((r['genre'],r['split']) for r in rows)
    if any(counts[(g,s)]!=SPLITS[g][i] for g in GENRES for i,s in enumerate(SPLIT_NAMES)):
        raise ValueError('Partition totals do not match fixed plan')
    return rows

def audit_cohort(rows):
    errors=[]
    if len(rows)!=1000:errors.append('human count is not 1000')
    ids=[r['excerpt_id'] for r in rows]
    if len(set(ids))!=len(ids):errors.append('duplicate excerpt IDs')
    counts=Counter((r['genre'],r['allocation_cell']) for r in rows)
    for genre,cells in QUOTAS.items():
        for cell,target in cells.items():
            if counts[(genre,cell)]!=target:errors.append(f'quota {genre}/{cell}: {counts[(genre,cell)]} != {target}')
    periods=Counter((r['genre'],r['period']) for r in rows)
    expected=[(220,30),(210,40),(180,20),(90,10),(70,30),(55,45)]
    for genre,(post,pre) in zip(GENRES,expected):
        if periods[(genre,'postwar')]!=post or periods[(genre,'prewar')]!=pre:errors.append('period quota '+genre)
    aliases=alias_map(rows);long=Counter();all_units=Counter();works=Counter();anonymous=Counter()
    for row in rows:
        names={aliases.get(identity(a),'author:'+identity(a)) for a in row['authors']}
        for name in names:
            all_units[name]+=1
            if row['variants']:long[name]+=1
        if row['variants']:works[row['work_id']]+=1
        if row['source_id']=='bnc' and row['genre']=='correspondence' and not names:anonymous[row['work_id']]+=1
        if row['prior_pilot_overlap'] and row.get('split') in {'internal_test','source_challenge'}:errors.append('prior pilot overlap in final holdout '+row['excerpt_id'])
    if max(all_units.values(),default=0)>5:errors.append('known-author total cap')
    if max(long.values(),default=0)>4:errors.append('known-author long-prose cap')
    if max(works.values(),default=0)>2:errors.append('long-prose work cap')
    if max(anonymous.values(),default=0)>5:errors.append('anonymous BNC donor-document cap')
    groups=group_rows(rows);partition_sets=defaultdict(set)
    for row in rows:partition_sets[groups.find('work:'+row['work_id'])].add(row.get('split'))
    if any(len(s)>1 for s in partition_sets.values()):errors.append('author/work/alias/source group crosses partitions')
    stored_groups=defaultdict(set)
    for row in rows:stored_groups[row['leakage_group']].add(row.get('split'))
    if any(len(s)>1 for s in stored_groups.values()):errors.append('stored leakage group crosses partitions')
    bloggers=[r.get('author_id') for r in rows if r['source_id']=='blog-authorship']
    if len(bloggers)!=84 or len(set(bloggers))!=84:errors.append('84 distinct blogger IDs required')
    if sum(r['genre'] in {'poetry','correspondence'} for r in rows)!=200:errors.append('natural-length count')
    publication=Counter(r['publication'] for r in rows)
    if max(publication.values(),default=0)>200:errors.append('single publication cap')
    source=Counter('gutenberg' if r['source_id'].startswith('gutenberg') else r['source_id'] for r in rows)
    if max(source.values(),default=0)>600:errors.append('acquisition source cap')
    seen=defaultdict(set);ss=[];near=[]
    for row in rows:
        current=shingles(row_text(row));hits=Counter(j for s in current for j in seen.get(s,()))
        for j,n in hits.items():
            if n/max(1,min(len(current),len(ss[j])))>=.8:near.append([rows[j]['excerpt_id'],row['excerpt_id']])
        j=len(ss);ss.append(current)
        for s in current:seen[s].add(j)
    if near:errors.append('near-duplicate selected units')
    actual=Counter((r['genre'],r.get('split')) for r in rows)
    if any(actual[(g,s)]!=SPLITS[g][i] for g in GENRES for i,s in enumerate(SPLIT_NAMES)):errors.append('partition quotas')
    return {'passed':not errors,'errors':errors,'near_duplicate_pairs':near,'human_count':len(rows),
            'genre_counts':dict(Counter(r['genre'] for r in rows)),'source_cell_counts':dict(Counter(r['allocation_cell'] for r in rows)),
            'period_counts':dict(Counter(r['period'] for r in rows)),'partition_counts':dict(Counter(r.get('split') for r in rows)),
            'known_author_identity_groups':len(all_units),'leakage_groups':len(stored_groups),
            'maximum_units_per_known_author':max(all_units.values(),default=0),'maximum_long_units_per_known_author':max(long.values(),default=0),
            'maximum_long_units_per_work':max(works.values(),default=0),'maximum_anonymous_bnc_donor_units':max(anonymous.values(),default=0),
            'prior_pilot_overlap_units_reserved_from_final_tests':sum(r['prior_pilot_overlap'] for r in rows)}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--selection',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();rows=jl(args.selection);checks=validate_sources(rows)
    write_jl(args.out/'source-validation.jsonl',checks)
    errors=[r for r in checks if not r['source_reconstruction_passed']]
    save_json(args.out/'source-validation-summary.json',{'checked':len(checks),'passed':len(checks)-len(errors),'failed':len(errors),'failures':errors})
    print(json.dumps({'checked':len(checks),'passed':len(checks)-len(errors),'failed':len(errors),'first_failures':errors[:5]},indent=2))
    if errors:raise SystemExit(1)
    rows=assign_partitions(rows);write_jl(args.out/'partitioned.private.jsonl',rows)
    cohort=audit_cohort(rows);save_json(args.out/'cohort-validation.json',cohort)
    if not cohort['passed']:raise ValueError(cohort['errors'])
    print(json.dumps({'partitions':dict(Counter(r['split'] for r in rows))}))

if __name__=='__main__':main()
