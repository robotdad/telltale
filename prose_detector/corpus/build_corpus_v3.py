"""Build a sizeable provenance-aware candidate pool, without declaring it audited."""
from prose_detector.common.paths import CONFIG_DIR
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import zipfile
import argparse
from prose_detector.common.storage import ROOT,check
from prose_detector.common.passage_boundaries import sentence_end


def norm(text):return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())
def sha(text):return hashlib.sha256(text.encode()).hexdigest()


class Groups:
    def __init__(self):self.parents={}
    def find(self,x):
        self.parents.setdefault(x,x)
        while self.parents[x]!=x:
            self.parents[x]=self.parents[self.parents[x]];x=self.parents[x]
        return x
    def union(self,a,b):
        a,b=self.find(a),self.find(b)
        if a!=b:self.parents[max(a,b)]=min(a,b)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-name',default='substantive-v3')
    args=parser.parse_args()
    if Path(args.output_name).name != args.output_name:
        raise ValueError('Output name must be a single directory component')
    config=json.loads((CONFIG_DIR / 'study_v3.json').read_text())
    check(100*1024**2,'corpus')
    out=ROOT/'corpus'/args.output_name;out.mkdir(exist_ok=False)
    inventory=ROOT/'corpus/oanc/metadata-inventory.jsonl'
    documents=[json.loads(l) for l in inventory.read_text().splitlines()]
    consumed=[]
    for path in [ROOT/'experiments/contemporary-v1/human-manifest.json',ROOT/'experiments/generalization-v2/frozen-manifest.json']:
        consumed.extend(json.loads(path.read_text()))
    blocked_authors={norm(a) for r in consumed for a in r['author_ids']}
    blocked_documents={r['document_id'] for r in consumed}
    groups=Groups();pool=[];decisions=Counter();evidence=[]
    with zipfile.ZipFile(ROOT/'corpus/oanc/OANC-1.0.1-UTF8.zip') as archive:
        for doc in documents:
            member=doc['archive_member'];authors=sorted({norm(a) for a in doc.get('authors',[])})
            reason=None
            if '/written_' not in member:reason='not written collection'
            elif not authors or any(a in {'anonymous','unknown','none','n/a'} for a in authors):reason='missing or anonymous author'
            elif set(authors)&blocked_authors or doc['document_id'] in blocked_documents:reason='author/document used in prior pilot or challenge'
            elif not doc.get('publication_dates'):reason='missing date evidence'
            if reason:decisions[reason]+=1;continue
            publication=('OANC/Slate' if '/slate/' in member else 'OANC/Verbatim' if '/verbatim/' in member else
                         'OANC/OUP' if '/OUP/' in member else 'OANC/Eggan' if '/eggan/' in member else 'OANC/technical' if '/technical/' in member else 'OANC/other')
            genre={'OANC/Slate':'journalism','OANC/Verbatim':'essays_reviews_memoir','OANC/Eggan':'fiction'}.get(publication,'expository')
            data=archive.read(member)
            assert hashlib.sha256(data).hexdigest()==doc['raw_sha256']
            text=data.decode('utf-8-sig');words=list(re.finditer(r'\S+',text))
            if len(words)<250:decisions['document too short for interior sampling']+=1;continue
            base='author:'+authors[0]
            for a in authors:groups.union(base,'author:'+a)
            work=('OUP:'+member.split('/OUP/',1)[1].split('/')[0]) if '/OUP/' in member else doc['document_id']
            groups.union(base,'work:'+work)
            for fraction in (.15,.3,.45,.6,.75):
                begin=int(len(words)*fraction)
                # Start after a sentence boundary, keeping an exact source span.
                while begin<len(words) and begin>0 and not sentence_end(words[begin-1].group()):begin+=1
                end=min(begin+180,len(words))
                while end<len(words) and end-begin<300 and not sentence_end(words[end-1].group()):end+=1
                if not 150<=end-begin<=300:continue
                startchar=words[begin].start();endchar=words[end-1].end();raw=text[startchar:endchar]
                passage=' '.join(raw.split())
                if '\ufffd' in passage or re.search(r'https?://|click here|all rights reserved|copyright',passage,re.I):
                    decisions['passage rejected by corruption/boilerplate screen']+=1;continue
                content_hash=sha(norm(passage))
                groups.union(base,'content:'+content_hash)
                pool.append({'passage_id':sha(member+':'+str(startchar))[:20], 'document_id':doc['document_id'],
                    'source':'OANC','publication':publication,'genre_provisional':genre,'authors':authors,'work_id':work,
                    'author_component_seed':base,'source_sha256':doc['raw_sha256'],'source_path':doc['raw_path'],
                    'source_offsets_decoded_chars':[startchar,endchar],'text':passage,'raw_text':raw,
                    'normalized_sha256':content_hash,'date_evidence':doc['publication_dates'],
                    'rights_evidence':'https://anc.org/data/oanc/download/','transformation':'Whitespace only; raw span retained',
                    'audit_status':'pending passage and metadata review','label':None,'split':None})
            evidence.append({'document_id':doc['document_id'],'authors':authors,'work':work,'date_evidence':doc['publication_dates']})
    # Join exact duplicates and any overlapping excerpt windows before considering splits.
    bydoc=defaultdict(list)
    for p in pool:bydoc[p['document_id']].append(p)
    seen_content=set();selected=[];counts=Counter();author_counts=Counter();work_counts=Counter();pub_counts=Counter()
    for p in sorted(pool,key=lambda r:sha(r['passage_id']+'substantive-v3')):
        component=groups.find(p.pop('author_component_seed'))
        p['author_component']=sha(component)[:20]
        genre=p['genre_provisional'];pub=p['publication']
        if counts[genre]>=config['genre_targets'][genre]:continue
        if pub_counts[pub]>=config['publication_caps'].get(pub,config['target_human_passages']):continue
        if author_counts[component]>=config['maximum_passages_per_author_component'] or work_counts[p['work_id']]>=config['maximum_passages_per_work']:continue
        if p['normalized_sha256'] in seen_content:continue
        start,end=p['source_offsets_decoded_chars']
        if any(q['document_id']==p['document_id'] and max(start,q['source_offsets_decoded_chars'][0])<min(end,q['source_offsets_decoded_chars'][1]) for q in selected):continue
        selected.append(p);seen_content.add(p['normalized_sha256']);counts[genre]+=1;author_counts[component]+=1;work_counts[p['work_id']]+=1;pub_counts[pub]+=1
    for filename,items in [('candidate-pool.jsonl',pool),('review-manifest.jsonl',selected),('document-evidence.jsonl',evidence)]:
        (out/filename).write_text(''.join(json.dumps(r)+'\n' for r in items),encoding='utf-8')
    summary={'target_human_passages':2000,'candidate_pool':len(pool),'selected_for_review':len(selected),
        'independent_author_components':len(author_counts),'distinct_author_strings':len({a for p in selected for a in p['authors']}),
        'works':len(work_counts),'publications':dict(pub_counts),'provisional_genres':dict(counts),
        'unfilled_genre_targets':{g:n-counts[g] for g,n in config['genre_targets'].items()},'screening_decisions':dict(decisions),
        'excluded_prior_author_strings':len(blocked_authors),'training_ready':False,
        'blocking_gaps':['Independent corpus and genre coverage below target','Passage-level review pending','Date/author alias verification pending','Near-duplicate cross-source check pending'],
        'notes':'Counts are automatically screened candidates, not audited human labels. No training/test split assigned. Exact duplicate components merged; near-duplicate review still required.'}
    (out/'coverage.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
