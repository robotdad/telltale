"""Create normalized diagnostic views without approving data or training anything."""
from prose_detector.common.paths import private_config
from collections import Counter
import hashlib
import json
from pathlib import Path
from prose_detector.common.comparison_normalization import whitespace, typography, without_bracket_citations
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants
from prose_detector.review.review_collection import OUT,FOLDER,features
from prose_detector.common.storage import check

def sha(text):return hashlib.sha256(text.encode()).hexdigest()

def main():
    check(100*1024**2)
    inputs=FOLDER/'comparison-views.jsonl'
    records=[json.loads(l) for l in inputs.read_text(encoding='utf-8').splitlines()]
    decisions=json.loads(private_config('collection_review_decisions.json').read_text(encoding='utf-8'))
    flags={r['source_id']:r for r in decisions['source_triage']}
    edits=decisions['exact_edits']
    modes={'whitespace':whitespace,'typography':typography,'citation_sensitivity':lambda t:without_bracket_citations(typography(t))}
    report={'training_started':False,'training_ready':False,'input_sha256':sha(inputs.read_text(encoding='utf-8')),
        'records':len(records),'modes':{},'review_decisions_sha256':sha(json.dumps(decisions,sort_keys=True)),
        'limitations':'Triage and bounded reading are not exhaustive approval. All records retained. Quarantine is a paired-set eligibility flag, not deletion.'}
    all_groups={}
    for r in records:all_groups.setdefault(r['source_id'],set()).add(r['family'])
    blocked={sid for sid,d in flags.items() if d['disposition']=='quarantine'} | set(decisions['additional_pair_quarantines'])
    report['quarantined_source_sets']=len(blocked)
    report['fully_matched_before_quarantine']=sum(len(v)==7 for v in all_groups.values())
    report['fully_matched_not_quarantined']=sum(len(v)==7 and sid not in blocked for sid,v in all_groups.items())
    report['not_quarantined_split_counts']=dict(Counter(r['split'] for r in records if r['family']=='human' and r['source_id'] not in blocked))
    for mode,transform in modes.items():
        counts=Counter(); newline_counts=Counter(); citation_counts=Counter(); changes=[]
        with (OUT/f'comparison-{mode}.jsonl').open('w',encoding='utf-8') as stream:
            for r in records:
                raw=r['prose_text']; text=raw; key=r['family']+':'+r['source_id']; ledger=[]
                for e in edits.get(key,[]):
                    assert text.count(e['old'])==1,(key,e)
                    start=text.index(e['old']);ledger.append({**e,'start_in_preceding_text':start,'end_in_preceding_text':start+len(e['old'])})
                    text=text.replace(e['old'],e['new'],1)
                text=transform(text)
                assert '\n' not in text and '\r' not in text
                if not ledger and mode=='whitespace': assert raw.split()==text.split()
                variants=approximate_variants(text)
                assert variants and len(variants)==3
                for v in variants:assert v['actual_words']==len(v['text'].split()) and v['sha256']==sha(v['text'])
                decision=flags.get(r['source_id'],{})
                out={k:r[k] for k in ('source_id','bundle_id','document_id','family','label','split','leakage_groups','genre')}
                out.update(genre_reviewed=decision.get('suggested_genre',r['genre']),original_prose_sha256=sha(raw),text=text,
                    sha256=sha(text),variants=variants,normalization=mode,exact_edit_ledger=ledger,
                    source_quarantined=r['source_id'] in blocked,training_ready=False)
                stream.write(json.dumps(out,ensure_ascii=False)+'\n')
                counts[r['family']]+=1
                newline_counts[r['family']]+=int('\n' in text)
                citation_counts[r['family']]+=int(features(variants[1]['text'])['bracket_citations']>0)
                if ledger:changes.append({'key':key,'edits':len(ledger)})
        report['modes'][mode]={'counts':dict(counts),'with_newlines':dict(newline_counts),'with_numeric_bracket_citations_500words':dict(citation_counts),'exact_edits':changes}
    report['storage']=check(0)
    (OUT/'normalization-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='modes'},indent=2))

if __name__=='__main__':main()
