"""Offline coverage, duplicate and grouping audit of canonical brief documents."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import re
from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.generation.brief_documents import load_bank,digest

STOP=set('a an the and or to of in on at by as is are was were be been being this that these those it its for from with without into about through who whose which their them they you your we our one two write writing article essay poem letter email report story chapter novel personal professional narrative self contained first third person use only requested work do not tools intended audience interested readers general read reader provide supplied notes fictional invented synthetic assignment people places quotations reporting following'.split())


def content_tokens(text):
    text=text.split('Return only the requested work.')[0]
    text=re.sub(r'\n\nThe intended audience is [^\n]+','',text)
    return [t for t in re.findall(r"[a-z]+(?:'[a-z]+)?",text.casefold()) if t not in STOP]


def audit():
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text(encoding='utf-8'))
    rows=load_bank(include_drafts=True,require_complete=True)
    errors=[]
    for field,expected in [('genre',config['genre_counts']),('prompt_family',config['prompt_family_counts'])]:
        if dict(Counter(r[field] for r in rows))!=expected:errors.append(field+' allocation differs')
    for genre,expected in config['subform_counts'].items():
        if dict(Counter(r['subform'] for r in rows if r['genre']==genre))!=expected:errors.append('subform allocation differs: '+genre)
    exact=defaultdict(list)
    for r in rows:exact[digest(' '.join(re.findall(r'\w+',r['prompt'].casefold())))].append(r['assignment_id'])
    duplicates=[v for v in exact.values() if len(v)>1]
    if duplicates:errors.append('Exact duplicate prompts')
    bags=[Counter(content_tokens(r['prompt'])) for r in rows]
    df=Counter(t for bag in bags for t in bag)
    vectors=[];norms=[];inverted=defaultdict(list)
    for i,bag in enumerate(bags):
        vec={t:(1+math.log(n))*(1+math.log((len(rows)+1)/(df[t]+1))) for t,n in bag.items()}
        vectors.append(vec);norms.append(math.sqrt(sum(v*v for v in vec.values())))
        for term,value in vec.items():inverted[term].append((i,value))
    dots=defaultdict(float)
    for posting in inverted.values():
        for x,(i,a) in enumerate(posting):
            for j,b in posting[x+1:]:dots[(i,j)]+=a*b
    pairs=[]
    for (i,j),dot in dots.items():
        score=dot/(norms[i]*norms[j]) if norms[i] and norms[j] else 0
        if score>=.2:pairs.append({'left':rows[i]['assignment_id'],'right':rows[j]['assignment_id'],'cosine':round(score,4),'same_genre':rows[i]['genre']==rows[j]['genre']})
    pairs.sort(key=lambda p:-p['cosine'])
    coverage={}
    for genre in config['genre_counts']:
        selected=[r for r in rows if r['genre']==genre]
        coverage[genre]={'briefs':len(selected),'subforms':dict(Counter(r['subform'] for r in selected)),'subject_tags':dict(Counter(t for r in selected for t in r['coverage']['subject'])),'audiences':dict(Counter(r['coverage']['audience'] for r in selected)),'prompt_families':dict(Counter(r['prompt_family'] for r in selected)),'splits':dict(Counter(r['split'] for r in selected))}
    report={'collection':'generated-representative-v2','checked_at':datetime.now(timezone.utc).isoformat(),'brief_count':len(rows),'source_documents':len({r['source_document'] for r in rows}),'exact_duplicate_groups':duplicates,'lexical_similarity_method':'TF-IDF content-word cosine after common instruction removal; threshold .55 is a review screen, not semantic equivalence proof; highest-ranked 30 also reviewed','near_duplicate_candidates':[p for p in pairs if p['cosine']>=.55],'ranked_review_pairs':pairs[:30],'coverage':coverage,'errors':errors,'automatic_checks_passed':not errors,'semantic_review_required':True,'model_calls':0,'prompt_bank_sha256':digest('\n'.join(r['assignment_id']+':'+r['prompt_sha256'] for r in sorted(rows,key=lambda r:r['assignment_id'])))}
    path=REPO_ROOT/'data/generation-plan/representative-v2/brief-bank-audit.json';path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    lookup={r['assignment_id']:r for r in rows}
    private=LOCAL_DATA/'briefs/representative-v2/duplicate-review.md';private.parent.mkdir(parents=True,exist_ok=True)
    text=['# Lexical near-duplicate review candidates','','This screen does not establish semantic duplication. Compare actual requested tasks.','']
    for p in pairs[:30]:
        text+=['## '+str(p['cosine'])+' — '+p['left']+' / '+p['right'],'',lookup[p['left']]['prompt'],'','---','',lookup[p['right']]['prompt'],'']
    private.write_text('\n'.join(text),encoding='utf-8')
    return report


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    result=audit()
    print(json.dumps({k:result[k] for k in ('brief_count','source_documents','exact_duplicate_groups','errors','automatic_checks_passed','prompt_bank_sha256')}|{'near_duplicate_candidates':len(result['near_duplicate_candidates'])},indent=2))


if __name__=='__main__':main()
