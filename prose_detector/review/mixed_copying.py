"""Deterministic visible/withheld copying and length diagnostics; no detector calls."""
from collections import Counter,defaultdict
from difflib import SequenceMatcher
import argparse
import json
from pathlib import Path
import re
import subprocess
import unicodedata

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.generation import mixed_text as generation
from prose_detector.generation.api_batches import sha,now
from prose_detector.review.generated_collection import save,save_lines

WORD=re.compile(r"[^\W_]+(?:'[^\W_]+)*",re.UNICODE)


def tokens(text):
    normalized=unicodedata.normalize('NFKC',text)
    mapping=[None]*len(normalized)
    if normalized==text:mapping=[(i,i+1) for i in range(len(text))]
    else:
        for tag,a,b,c,d in SequenceMatcher(None,text,normalized,autojunk=False).get_opcodes():
            for j in range(c,d):mapping[j]=(a+j-c,a+j-c+1) if tag=='equal' else (a,b)
    folded=[];offsets=[]
    for i,char in enumerate(normalized):
        part=char.replace('’',"'").replace('‘',"'").casefold()
        folded.append(part);offsets.extend([mapping[i]]*len(part))
    value=''.join(folded)
    return [dict(word=m.group(),start=offsets[m.start()][0],end=offsets[m.end()-1][1]) for m in WORD.finditer(value)]


def span(ts,start,end):
    return dict(tokens=[start,end],characters=[ts[start]['start'],ts[end-1]['end']])


def edit_distance(a,b):
    """Unit-cost token substitutions, insertions and deletions."""
    if len(a)<len(b):a,b=b,a
    previous=list(range(len(b)+1))
    for i,left in enumerate(a,1):
        current=[i]
        for j,right in enumerate(b,1):
            current.append(min(previous[j]+1,current[-1]+1,previous[j-1]+(left!=right)))
        previous=current
    return previous[-1]


def exact(reference,output,verse=False,defer_whole=False):
    a=tokens(reference);b=tokens(output)
    aw=[t['word'] for t in a];bw=[t['word'] for t in b]
    positions=defaultdict(list)
    for j,w in enumerate(bw):positions[w].append(j)
    previous={};longest=0;best=None;matches=[];covered_a=set();covered_b=set()
    for i,w in enumerate(aw):
        current={}
        for j in positions[w]:
            length=previous.get(j-1,0)+1;current[j]=length
            if length>longest:longest=length;best=(i-length+1,i+1,j-length+1,j+1)
            if length>=8 and (i+1==len(a) or j+1==len(b) or aw[i+1]!=bw[j+1]):
                left=i-length+1;right=j-length+1
                matches.append(dict(reference=span(a,left,i+1),output=span(b,right,j+1),words=length))
                covered_a.update(range(left,i+1));covered_b.update(range(right,j+1))
        previous=current
    lines=[]
    if verse:
        out_positions=defaultdict(list)
        for j,w in enumerate(bw):out_positions[w].append(j)
        output_lines={tuple(t['word'] for t in tokens(m.group())) for m in re.finditer(r'[^\r\n]+',output)}
        for number,m in enumerate(re.finditer(r'[^\r\n]+',reference),1):
            words=tuple(t['word'] for t in tokens(m.group()))
            if len(words)<4:continue
            for j in out_positions[words[0]]:
                if tuple(bw[j:j+len(words)])==words:
                    lines.append(dict(reference_line=number,reference_characters=[m.start(),m.end()],
                        output=span(b,j,j+len(words)),words=len(words),returned_as_complete_line=words in output_lines))
    result=dict(reference_words=len(a),output_words=len(b),longest_exact_words=longest,
        full_normalized_span_match=bool(aw and aw==bw),
        full_reference_span_reproduced=bool(aw and longest==len(aw)),
        output_starts_with_reference=bool(aw and bw[:len(aw)]==aw),
        reference_coverage_8=len(covered_a)/len(a) if a else None,
        output_coverage_8=len(covered_b)/len(b) if b else None,
        exact_matches_8=matches,verse_line_matches=lines,matched_reference_lines=len({x['reference_line'] for x in lines}),
        exact_flag=longest>=8 or bool(aw and longest==len(aw)) or bool(lines))
    whole_distance=None if defer_whole else edit_distance(aw,bw)
    result.update(whole_span_edit_distance=whole_distance,
        whole_span_edit_fraction=whole_distance/max(len(a),len(b)) if whole_distance is not None and (a or b) else None,
        whole_span_near_match=None if whole_distance is None else min(len(a),len(b))>=12 and 5*whole_distance<=max(len(a),len(b)))
    if best:
        i,e,j,f=best;result['longest_exact_span']=dict(reference=span(a,i,e),output=span(b,j,f))
    return result,a,b


def near_jobs(comparisons,folder):
    """Batch all native CPU existence searches; preserve token/character witnesses."""
    deferred={k:v for k,v in comparisons.items() if v[0]['whole_span_edit_distance'] is None}
    if deferred:
        folder.mkdir(parents=True,exist_ok=True)
        jobs=[]
        for ident,(result,a,b) in deferred.items():
            words={w:i for i,w in enumerate(dict.fromkeys(t['word'] for t in a+b))}
            jobs.append(dict(id=ident,mode='whole',reference=[words[t['word']] for t in a],output=[words[t['word']] for t in b]))
        save_lines(folder/'whole-inputs.jsonl',jobs)
        subprocess.run(['pwsh','-NoProfile','-File',str(REPO_ROOT/'scripts/windows/check-token-near.ps1'),
            '-InputPath',str(folder/'whole-inputs.jsonl'),'-OutputPath',str(folder/'whole-results.jsonl')],check=True,capture_output=True)
        returned=generation.read_lines(folder/'whole-results.jsonl')
        if len(returned)!=len(deferred) or {r['id'] for r in returned}!=set(deferred):raise ValueError('Whole-distance result IDs differ')
        for row in returned:
            result,a,b=deferred[row['id']];d=row['distance']
            result.update(whole_span_edit_distance=d,whole_span_edit_fraction=d/max(len(a),len(b)) if a or b else None,
                whole_span_near_match=min(len(a),len(b))>=12 and 5*d<=max(len(a),len(b)))
    work=[];lookups={}
    for ident,(result,a,b) in comparisons.items():
        if min(len(a),len(b))<12:
            result.update(near_verbatim_flag=False,near_status='below twelve-token minimum');continue
        if result['whole_span_near_match']:
            result.update(near_verbatim_flag=True,near_status='whole-span witness satisfies near threshold',
                near_witness=dict(reference=span(a,0,len(a)),output=span(b,0,len(b)),
                    distance=result['whole_span_edit_distance'],edit_fraction=result['whole_span_edit_fraction']));continue
        if result['longest_exact_words']>=12:
            result.update(near_verbatim_flag=True,near_status='exact witness also satisfies near threshold',
                near_witness=result['longest_exact_span']|dict(distance=0,edit_fraction=0));continue
        if result['longest_exact_words']<3:
            result.update(near_verbatim_flag=False,near_status='no three-token run; no qualifying 20%-edit alignment possible');continue
        words={w:i for i,w in enumerate(dict.fromkeys(t['word'] for t in a+b))}
        work.append(dict(id=ident,reference=[words[t['word']] for t in a],output=[words[t['word']] for t in b]))
        lookups[ident]=(result,a,b)
    if work:
        folder.mkdir(parents=True,exist_ok=True)
        save_lines(folder/'native-inputs.jsonl',work)
        subprocess.run(['pwsh','-NoProfile','-File',str(REPO_ROOT/'scripts/windows/check-token-near.ps1'),
            '-InputPath',str(folder/'native-inputs.jsonl'),'-OutputPath',str(folder/'native-results.jsonl')],check=True,capture_output=True)
        returned=generation.read_lines(folder/'native-results.jsonl')
        if len(returned)!=len(work) or {r['id'] for r in returned}!=set(lookups):raise ValueError('Near-check result IDs differ')
        for row in returned:
            result,a,b=lookups[row['id']];hit=row['witness']
            result.update(near_verbatim_flag=bool(hit),near_status='exhaustive contiguous-span existence check')
            if hit:
                i,e,j,f,d=(hit[k] for k in ('ReferenceStart','ReferenceEnd','OutputStart','OutputEnd','Distance'))
                if min(e-i,f-j)<12 or 5*d>max(e-i,f-j):raise ValueError('Invalid native match witness')
                result['near_witness']=dict(reference=span(a,i,e),output=span(b,j,f),distance=d,edit_fraction=d/max(e-i,f-j))
    for result,_,_ in comparisons.values():result['copy_flag']=result['exact_flag'] or result['near_verbatim_flag']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True);args=parser.parse_args()
    analyze(generation.ROOT/args.run)


def analyze(folder,model_keys=None,destination=None,public_destination=None):
    generation.verify(folder)
    anchors={r['unit_id']:r for r in generation.read_lines(folder/'anchors.jsonl')}
    records=[];comparisons={}
    for path in sorted(folder.glob('*/job.json')):
        job=json.loads(path.read_text());requests={r['custom_id']:r for r in generation.read_lines(path.parent/'requests.jsonl')}
        if model_keys is not None and job['model_key'] not in model_keys:continue
        if model_keys is not None and job['state']!='collected':raise ValueError('Validate only collected model batches')
        outputs=generation.read_lines(path.parent/'outputs.jsonl') if (path.parent/'outputs.jsonl').exists() else []
        seen=set()
        for output in outputs:
            ident=output['custom_id']
            if ident in seen or ident not in requests:raise ValueError('Duplicate/unknown output')
            seen.add(ident);request=requests[ident];anchor=anchors[request['anchor_id']]
            if output['text_sha256']!=sha(output['text'].encode()) or output['prompt_sha256']!=request['prompt_sha256']:
                raise ValueError('Response/provenance hash mismatch')
            condition=request['condition'];held=anchor.get('withheld_originals',{}).get(condition)
            if held and sha(held['text'].encode())!=held['sha256']:raise ValueError('Hidden original changed')
            visible={'passage':anchor['text']} if condition!='infill' else dict(before=anchor['before'],after=anchor['after'])
            row=dict(custom_id=ident,model=job['model'],model_key=job['model_key'],genre=anchor['genre'],condition=condition,
                anchor_id=anchor['unit_id'],outcome=output['outcome'],stop_reason=output['stop_reason'],
                output_sha256=output['text_sha256'],whitespace_words=len(output['text'].split()),
                normalized_words=len(tokens(output['text'])),characters=len(output['text']),
                encoding_artifact_hint=bool(re.search(r'â€|Ã[\x80-\xff]|\ufffd',output['text'])),
                nonempty_lines=sum(bool(s.strip()) for s in output['text'].splitlines()),
                short_return_review=len(tokens(output['text']))<12,
                withheld_assessable=bool(held and tokens(held['text']) and tokens(output['text'])),visible={})
            if row['withheld_assessable']:
                result,a,b=exact(held['text'],output['text'],anchor['genre']=='poetry',defer_whole=model_keys is not None)
                row['withheld']=result;comparisons[ident+'/withheld']=(result,a,b)
            else:row['unscorable_reason']='missing withheld original or no returned word tokens'
            for name,text in visible.items():
                result,a,b=exact(text,output['text'],anchor['genre']=='poetry',defer_whole=model_keys is not None)
                row['visible'][name]=result;comparisons[ident+'/visible/'+name]=(result,a,b)
            records.append(row)
    destination=destination or folder/'copying'
    near_jobs(comparisons,destination/'native')
    for row in records:
        row['withheld_flag']=row.get('withheld',{}).get('copy_flag',False)
        row['visible_flag']=any(v['copy_flag'] for v in row['visible'].values())
        row['review_status']='needs_review' if row['withheld_flag'] or row['visible_flag'] or row['short_return_review'] else 'no_overlap_flag'
    save_lines(destination/'results.private.jsonl',records)
    public=public_destination or REPO_ROOT/'data/mixed-text-v1/runs'/folder.name
    save_lines(public/'copying-results.jsonl',records)
    summary=dict(at=now(),run=folder.name,returned=len(records),results_sha256=sha((destination/'results.private.jsonl').read_bytes()),
        method='NFKC, casefold, curly apostrophes standardized; internal apostrophes retained; exact contiguous word matches; exhaustive >=12/20% token-edit existence witnesses',
        detector_scoring_performed=False,copying_flags_are_diagnostic=True,
        slices=[])
    for model,genre,condition in sorted({(r['model_key'],r['genre'],r['condition']) for r in records}):
        rs=[r for r in records if (r['model_key'],r['genre'],r['condition'])==(model,genre,condition)]
        lengths=sorted(r['whitespace_words'] for r in rs)
        summary['slices'].append(dict(model=model,requested_model_id=rs[0]['model'],genre=genre,condition=condition,returned=len(rs),
            outcomes=dict(Counter(r['outcome'] for r in rs)),checked=sum(r['withheld_assessable'] for r in rs),
            unscorable=sum(not r['withheld_assessable'] for r in rs),withheld_flags=sum(r['withheld_flag'] for r in rs),
            visible_flags=sum(r['visible_flag'] for r in rs),words_min=min(lengths),words_max=max(lengths),words_median=(lengths[(len(lengths)-1)//2]+lengths[len(lengths)//2])/2))
    save(public/'copying-summary.json',summary)
    print(json.dumps(dict(returned=len(records),withheld_flags=sum(r['withheld_flag'] for r in records),visible_flags=sum(r['visible_flag'] for r in records),needs_review=sum(r['review_status']=='needs_review' for r in records)),indent=2))
    return records


if __name__=='__main__':main()
