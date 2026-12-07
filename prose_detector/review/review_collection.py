"""Read-only corpus diagnostics and deterministic reading packets; no model fitting."""
from collections import Counter, defaultdict
from itertools import combinations
import hashlib
import json
import re
from statistics import median
from prose_detector.generation.generate_claude_corpus import FOLDER, briefs_available
from prose_detector.common.storage import ROOT, check

OUT = FOLDER / 'review-v1'
FAMILIES = ('human', 'sol', 'terra', 'luna', 'opus', 'sonnet', 'haiku')

def dump(name, obj):
    (OUT/name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')

def stats(values):
    vals=sorted(values)
    return dict(n=len(vals), min=vals[0], p10=vals[int((len(vals)-1)*.1)], median=median(vals), p90=vals[int((len(vals)-1)*.9)], max=vals[-1])

def features(text):
    words=text.split()
    return {'words':len(words), 'paragraphs':len([p for p in re.split(r'\n\s*\n',text) if p.strip()]),
        'newlines':text.count('\n'), 'curly_quotes':sum(text.count(x) for x in '“”‘’'),
        'em_dash':text.count('—'), 'ascii_double_quotes':text.count('"'),
        'bracket_citations':len(re.findall(r'\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]',text)),
        'digit_tokens':sum(any(c.isdigit() for c in w) for w in words),
        'markdown_bold':text.count('**'), 'replacement_chars':text.count('\ufffd'),
        'list_lines':len(re.findall(r'(?m)^\s*(?:[-*•]|\d+[.)])\s+',text))}

def main():
    check(30*1024**2)
    OUT.mkdir(exist_ok=True)
    briefs=briefs_available()
    rows=[json.loads(l) for l in (FOLDER/'comparison-views.jsonl').read_text(encoding='utf-8').splitlines()]
    humans=[json.loads(l) for l in (FOLDER.parent/'human-length-views-v3.jsonl').read_text(encoding='utf-8').splitlines()]
    meta={r['bundle_id']:r for r in humans}
    groups=defaultdict(dict)
    for r in rows: groups[r['source_id']][r['family']]=r
    matched={k for k,v in groups.items() if len(v)==7}
    summary={'training_started':False,'method':'Descriptive diagnostics only; no fitted classifier or optimized threshold.',
        'sources':dict(Counter(r['source'] for r in humans)), 'genres':dict(Counter(r['genre'] for r in humans)),
        'splits':dict(Counter(r['split'] for r in humans)), 'author_components':len({g for r in humans for g in r['leakage_groups']}),
        'source_genres':dict(Counter(r['source']+'/'+r['genre'] for r in humans)),
        'source_splits':dict(Counter(r['source']+'/'+r['split'] for r in humans)),
        'requested_lengths':dict(Counter(str(r['target_words']) for r in briefs.values())), 'lengths':{},'features':{}}
    feature_rows=[]
    for f in FAMILIES:
        sub=[r for r in rows if r['family']==f and r['source_id'] in matched]
        summary['lengths'][f]={str(t):stats([next(v['actual_words'] for v in r['variants'] if v['target_words']==t) for r in sub]) for t in (200,500,1000)}
        summary['lengths'][f]['full']=stats([len(r['prose_text'].split()) for r in sub])
        summary['lengths'][f]['outside_10pct']={str(t):sum(not next(v['within_nominal_band'] for v in r['variants'] if v['target_words']==t) for r in sub) for t in (200,500,1000)}
        vals=[features(r['variants'][1]['text']) for r in sub]
        summary['features'][f]={key:{'median':median(v[key] for v in vals),'present':sum(v[key]>0 for v in vals),'n':len(vals)} for key in vals[0]}
        for r in sub:
            feature_rows.append({'source_id':r['source_id'],'family':f,'genre':r['genre'],'split':r['split'],**features(r['variants'][1]['text'])})
    # Group leakage is distinct from text overlap.
    component_splits=defaultdict(set)
    for r in humans:
        for g in r['leakage_groups']: component_splits[g].add(r['split'])
    summary['cross_split_components']={k:sorted(v) for k,v in component_splits.items() if len(v)>1}
    # Five-word shingles, overlap coefficient. Candidate generation uses inverted index.
    shingles=[]; inverted=defaultdict(list)
    for i,r in enumerate(rows):
        words=re.findall(r"[\w']+",r['prose_text'].lower())
        sh={hashlib.blake2b(' '.join(words[j:j+5]).encode(),digest_size=8).digest() for j in range(len(words)-4)}
        shingles.append(sh)
        for s in sh: inverted[s].append(i)
    counts=Counter()
    for ids in inverted.values():
        if len(ids)>1:
            for i,j in combinations(ids,2): counts[i,j]+=1
    overlap=[]
    for (i,j),n in counts.items():
        score=n/min(len(shingles[i]),len(shingles[j]))
        if score>=.2:
            a,b=rows[i],rows[j]
            overlap.append({'a':a['source_id']+':'+a['family'],'b':b['source_id']+':'+b['family'],
                'overlap_coefficient':round(score,4),'shared_shingles':n,'cross_split':a['split']!=b['split'],'same_source':a['source_id']==b['source_id']})
    summary['five_word_overlap_at_least_20pct']=sorted(overlap,key=lambda r:-r['overlap_coefficient'])
    # Source dates remain evidence fields; do not equate edition/capture years to composition.
    date_evidence=[]
    for filename in ('bnc-length-candidates.jsonl','nonbnc-length-candidates.jsonl','essay-length-candidates-v2.jsonl'):
        for line in (FOLDER.parent/filename).read_text(encoding='utf-8').splitlines():
            r=json.loads(line)
            date_evidence.append({k:r.get(k) for k in ('bundle_id','source','authors','date_evidence','publication','review_status')})
    dump('date-evidence.json',date_evidence)
    # Select 1 matched source per genre from train/development if possible; add a PDR essay.
    selected=[]
    for genre in sorted(summary['genres']):
        eligible=[sid for sid in matched if briefs[sid]['genre']==genre and not briefs[sid].get('source_issue')]
        if not eligible: eligible=[sid for sid in matched if briefs[sid]['genre']==genre]
        eligible.sort(key=lambda sid:({'development':0,'train':1,'calibration':2,'test':3,'source_holdout':4}[briefs[sid]['split']],hashlib.sha256(('review-v1'+sid).encode()).hexdigest()))
        selected.append(eligible[0])
    pdr=[sid for sid in matched if meta[briefs[sid]['bundle_id']]['source']=='PDR' and briefs[sid]['split'] in ('train','development') and sid not in selected]
    if pdr: selected.append(sorted(pdr,key=lambda sid:hashlib.sha256(('review-v1'+sid).encode()).hexdigest())[0])
    dump('reading-selection.json',[{'id':sid,'brief':briefs[sid], 'source':meta[briefs[sid]['bundle_id']]['source']} for sid in selected])
    for i,sid in enumerate(selected):
        lines=[f'# Review {i}: {sid}', json.dumps(briefs[sid],ensure_ascii=False)]
        for f in FAMILIES: lines += [f'\n## {f}',groups[sid][f]['prose_text']]
        (OUT/f'reading-{i}.md').write_text('\n'.join(lines),encoding='utf-8')
    flagged=[]
    for sid,b in briefs.items():
        if not b.get('source_issue'): continue
        r=groups[sid]['human']; text=r['prose_text']
        flagged.append({'source_id':sid,'issue':b['source_issue'],'genre':b['genre'],'split':b['split'],'source':meta[b['bundle_id']]['source'],
            'brief':b['brief'],'text':text,'sha256':r['prose_text_sha256']})
    dump('flagged-sources.json',flagged)
    (OUT/'feature-rows.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in feature_rows),encoding='utf-8')
    dump('diagnostics.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k not in ('features','lengths','source_splits')},indent=2))
    print('READING',json.dumps(selected))

if __name__=='__main__': main()
