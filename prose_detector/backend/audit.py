"""Reproducible, private-fixture HTTP audit; exports metadata, never source text."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from urllib.parse import urlsplit

from prose_detector.backend.scanner import document,windows,digest
from prose_detector.backend.document_policy import summarize_document

C='encoder-ettin-mixed-v3-c-epoch-1'


def read_lines(path):
    with path.open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def stable(row):return digest('backend-audit-v1:'+row['id'])


def select_rows(sources,baseline,per_cell=20):
    by_id={r['id']:r for r in sources};groups=defaultdict(list)
    for key,prediction in baseline.items():
        row=by_id.get(key)
        if row and prediction.get('selection_eligible',True):
            groups[(row['kind'],row['panel'],row['genre'])].append(row)
    selected={}
    for _,rows in sorted(groups.items()):
        if rows[0]['kind']=='human' and rows[0]['panel']!='original':continue
        buckets=defaultdict(list)
        for row in sorted(rows,key=stable):buckets[(row.get('generator') or '',row.get('condition') or '')].append(row)
        chosen=[]
        while buckets and len(chosen)<per_cell:
            for key in list(sorted(buckets)):
                chosen.append(buckets[key].pop(0))
                if not buckets[key]:del buckets[key]
                if len(chosen)==per_cell:break
        for row in chosen:selected[row['id']]=(row,'stratified')
    for key,prediction in baseline.items():
        if prediction['kind']=='human' and prediction.get('flagged') and key in by_id:
            selected.setdefault(key,(by_id[key],'known_human_false_flag'))
    return list(selected.values())


def contract(text,response,key,policy=None):
    failures=[];result=response['results'][key]
    def check(ok,name):
        if not ok:failures.append(name)
    check(response['input_sha256']==digest(text),'input_hash')
    check(response['canonical_sha256']==digest(document(text)['canonical']),'canonical_hash')
    check(result['model']['id']==key,'version_identity')
    score=result['document_score'];threshold=result['threshold']
    check(result['probability_ai'] is None,'no_uncalibrated_probability')
    check(score is None or (math.isfinite(score) and 0<=score<=1),'finite_score')
    check(result['flagged']==(score>=threshold if score is not None else None),'presence_decision')
    last=0
    for h in result['highlights']:
        a,b=h['start'],h['end']
        check(last<=a<b<=len(text),'highlight_coordinates')
        if 0<=a<b<=len(text):
            check(len(text[:a].encode('utf-16-le'))//2==h['start_utf16'],'utf16_start')
            check(len(text[:b].encode('utf-16-le'))//2==h['end_utf16'],'utf16_end')
        last=b
    summary=summarize_document(document(text),result,policy)
    check(summary==result['document_classification'],'character_accounting_and_policy')
    words=result.get('word_scores',[])
    if words:
        scores=[w['score'] for w in words if w['score'] is not None]
        check(len(scores)==result['scored_words'],'scored_word_count')
        check(sum(s>=threshold for s in scores)==result['highlighted_words'],'highlighted_word_count')
        check((max(scores) if scores else None)==score,'document_maximum')
        check(len(words)==result['canonical_words'],'canonical_word_count')
    def no_body(value):
        if isinstance(value,dict):return not any(k in ('text','prompt','token_ids','token_labels') for k in value) and all(no_body(v) for v in value.values())
        if isinstance(value,list):return all(no_body(v) for v in value)
        return True
    check(no_body(response),'no_source_body_echo')
    return failures


def run(fixtures,baseline_path,out,base='http://127.0.0.1:8087',per_cell=20):
    if per_cell<=0:raise ValueError('per_cell must be positive')
    if urlsplit(base).hostname not in ('127.0.0.1','localhost','::1'):raise ValueError('Private fixture audits require a loopback endpoint or an authenticated SSH forward')
    if (out/'summary.json').exists():raise ValueError('Prior audit exists; use a new output directory')
    out.mkdir(parents=True,exist_ok=True)
    private=out/'private';private.mkdir(exist_ok=True)
    baseline={r['id']:r for r in read_lines(baseline_path)}
    sources=[row for path in fixtures for row in read_lines(path)]
    selected=select_rows(sources,baseline,per_cell)
    headers={'Content-Type':'application/json','Host':'detector.example.org:8453','Origin':'https://detector.example.org:8453'}
    records=[];requests=[];ui=[]
    def call(payload):
        started=time.monotonic()
        try:
            with urlopen(Request(base+'/v1/analyze',data=json.dumps(payload,allow_nan=False).encode(),headers=headers),timeout=600) as response:
                return response.status,json.load(response),time.monotonic()-started
        except HTTPError as error:return error.code,json.load(error),time.monotonic()-started
    def execute(row,reason,payload,compare=True):
        status,response,elapsed=call(payload);key=payload['model_ids'][0]
        failures=contract(payload['text'],response,key,payload.get('document_policy')) if status==200 else ['unexpected_http_status']
        result=response.get('results',{}).get(key,{})
        old=baseline.get(row['id']) if compare and key==C else None
        if old:
            if result.get('flagged')!=old['flagged']:failures.append('saved_decision_parity')
            a,b=result.get('document_score'),old['document_score']
            if (a is None)!=(b is None) or (a is not None and abs(a-b)>1e-5):failures.append('saved_score_parity')
        record=dict(id=row['id'],reason=reason,kind=row['kind'],panel=row['panel'],genre=row['genre'],generator=row.get('generator'),condition=row.get('condition'),model_id=key,http_status=status,seconds=elapsed,status=result.get('status'),flagged=result.get('flagged'),score=result.get('document_score'),threshold=result.get('threshold'),word_count=result.get('canonical_words'),highlights=len(result.get('highlights',[])),classification=result.get('document_classification'),failures=failures)
        records.append(record);requests.append(dict(id=row['id'],reason=reason,request=payload,response=response))
        if len(records)%25==0:(out/'progress.json').write_text(json.dumps(dict(done=len(records),contract_failures=sum(bool(r['failures']) for r in records)))+'\n',encoding='utf-8')
        return response
    for row,reason in selected:
        payload=dict(text=row['text'],model_ids=[C],include_word_scores=True,form='verse' if row['genre']=='poetry' else 'prose',short_text_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported')
        response=execute(row,reason,payload)
        identity=(row['kind'],row['panel'],row['genre'])
        if not any(tuple(r['cell'])==identity for r in ui) and len(ui)<24:
            ui.append(dict(id=row['id'],cell=identity,request=payload|dict(include_word_scores=False),response=response))
    # Whitespace changes preserve prose scores/flags, not original character fractions.
    variants=[(row,reason) for row,reason in selected if row['genre']!='poetry'][:18]
    for row,_ in variants:
        payload=dict(text=' \n\t '.join(row['text'].split()),model_ids=[C],include_word_scores=True,short_text_policy='whole' if row['genre']=='correspondence' else 'unsupported')
        execute(row,'whitespace_reflow',payload)
    # Reuse known scores for alternative policy and cutoff settings.
    for row,_ in selected[:12]:
        payload=dict(text=row['text'],model_ids=[C],include_word_scores=True,form='verse' if row['genre']=='poetry' else 'prose',short_text_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported',document_policy={})
        execute(row,'coverage_policy',payload)
        execute(row,'cutoff_override',payload|dict(evidence_cutoffs={C:.5}),False)
    validation=[]
    for name,payload,expected in [('empty',dict(text='',model_ids=[C]),200),('short',dict(text='A short test.',model_ids=[C]),200),('unknown_model',dict(text='words',model_ids=['unknown-model']),400),('unknown_field',dict(text='words',model_ids=[C],threshold=.5),400),('reversed_policy',dict(text='words',model_ids=[C],document_policy={'ai_minimum_fraction':.1}),400)]:
        status,response,_=call(payload);validation.append(dict(case=name,http_status=status,expected=expected,passed=status==expected and (response['results'][C]['flagged'] is None if status==200 else True)))
    # A small independent model comparison, grouped to avoid repeated cold switches.
    controls=[]
    for row,_ in selected:
        if (row['kind'],row['genre']) not in {(r['kind'],r['genre']) for r in controls}:controls.append(row)
    for key in ['encoder-ettin-mixed-v3-b-epoch-2','encoder-ettin-mixed-v3-a-epoch-1','encoder-ettin-layout-v2-head-200']:
        for row in controls:
            execute(row,'checkpoint_comparison',dict(text=row['text'],model_ids=[key],include_word_scores=True,form='verse' if row['genre']=='poetry' else 'prose',short_text_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported'),False)
    summary=dict(schema_version=1,diagnostic_only=True,per_cell=per_cell,base_documents=len(selected),requests=len(records),by_cell=dict(Counter('|'.join([r['kind'],r['panel'],r['genre']]) for r in records if r['reason']=='stratified')),contract_failures=[dict(id=r['id'],reason=r['reason'],failures=r['failures']) for r in records if r['failures']],validation=validation,by_model={})
    for key in sorted({r['model_id'] for r in records}):
        rows=[r for r in records if r['model_id']==key and r['reason'] in ('stratified','known_human_false_flag','checkpoint_comparison')]
        summary['by_model'][key]={kind:dict(documents=len([r for r in rows if r['kind']==kind]),scored=sum(r['status']=='scored' for r in rows if r['kind']==kind),flagged=sum(r['flagged'] is True for r in rows if r['kind']==kind)) for kind in ['human','ai','mixed']}
    (private/'requests-responses.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in requests),encoding='utf-8')
    (private/'ui-cases.json').write_text(json.dumps(ui,ensure_ascii=False),encoding='utf-8')
    (out/'results.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(base_documents=len(selected),requests=len(records),contract_failures=len(summary['contract_failures']),output=str(out))))
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixtures',nargs='+',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--base',default='http://127.0.0.1:8087');p.add_argument('--per-cell',type=int,default=20);a=p.parse_args()
    run(a.fixtures,a.baseline,a.output,a.base,a.per_cell)


if __name__=='__main__':main()
