"""Replay fixed document policies from retained highlights; never loads a model."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from prose_detector.backend.document_policy import summarize_document, validate_policy
from prose_detector.backend.scanner import document, windows, digest


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay(predictions, fixtures, output, policy=None):
    policy=validate_policy({} if policy is None else policy)
    rows=[json.loads(line) for line in predictions.read_text(encoding='utf-8').splitlines() if line]
    wanted={r['id'] for r in rows}
    if len(wanted)!=len(rows):raise ValueError('Duplicate prediction IDs')
    sources={}
    for path in fixtures:
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line)
                if r['id'] in wanted:
                    if r['id'] in sources:raise ValueError('Duplicate fixture IDs')
                    sources[r['id']]=r
    if set(sources)!=wanted:raise ValueError('Missing private fixtures')
    records=[]
    for row in rows:
        source=sources[row['id']];text=source['text']
        if digest(text)!=row['text_sha256']:raise ValueError('Fixture hash mismatch')
        doc=document(text)
        plan=windows(doc,row['window_words'],form='verse' if row['genre']=='poetry' else 'prose',short_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported')
        if bool(plan)!=(row['status']=='scored'):raise ValueError('Support differs from saved evaluation')
        if len(doc['words'])!=row['canonical_words']:raise ValueError('Canonical word count differs')
        result=dict(windows=plan,highlights=row['highlights'],flagged=row['flagged'],scored_words=len({i for w in plan for i in range(w['word_start'],w['word_end'])}))
        summary=summarize_document(doc,result,policy)
        records.append({k:row[k] for k in ['id','model_id','genre','kind','panel','split','generator','cutoff','status']}|dict(document_classification=summary))
    slices=defaultdict(list)
    for r in records:
        slices['all'].append(r)
        for field in ['kind','genre','generator','split']:
            slices[f'{field}:{r[field]}'].append(r)
        slices[f"panel_kind:{r['panel']}:{r['kind']}"].append(r)
        slices[f"kind_genre:{r['kind']}:{r['genre']}"].append(r)
        if r['kind']=='human' and r['genre']!='poetry':slices['human_nonpoetry'].append(r)
    report=dict(schema_version=1,diagnostic_only=True,policy=policy,models=sorted({r['model_id'] for r in records}),evidence_cutoffs=sorted({r['cutoff'] for r in records}),sources=dict(predictions_sha256=sha(predictions),fixture_sha256=[sha(p) for p in fixtures]),slices={})
    for key,items in sorted(slices.items()):
        report['slices'][key]=dict(documents=len(items),labels=dict(Counter(r['document_classification']['label'] or 'Unclassified' for r in items)),any_ai_evidence=sum(r['document_classification']['any_ai_evidence'] is True for r in items))
    output.mkdir(parents=True,exist_ok=True)
    (output/'predictions.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in records),encoding='utf-8')
    (output/'summary.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8')
    lines=['# Document classification policy replay','',f"Fixed {policy['ai_minimum_fraction']:.0%} AI-highlight / {policy['human_minimum_unhighlighted_fraction']:.0%} unhighlighted policy, applied to saved highlights. No inference, threshold search or checkpoint changes. Human is a coverage-policy label, not proof of human authorship. Unclassified inputs have no complete supported analysis.",'','| Population | Documents | Human | Mixed | AI | Unclassified | Any AI evidence |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for key in ['human_nonpoetry','kind:human','panel_kind:original:ai','panel_kind:conditional_isolated:ai','kind:mixed']:
        if key not in report['slices']:continue
        r=report['slices'][key];c=r['labels']
        lines.append(f"| {key} | {r['documents']} | {c.get('Human',0)} | {c.get('Mixed',0)} | {c.get('AI',0)} | {c.get('Unclassified',0)} | {r['any_ai_evidence']} |")
    lines.extend(['','The JSON summary also breaks down genre, exact generator model ID and split. Fractions count original Unicode characters in the union of scored windows, including internal whitespace; leading/trailing whitespace is excluded. Incomplete coverage receives no label. These are descriptive replays of already opened diagnostics, not evidence for selecting new defaults.',''])
    (output/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--predictions',type=Path,required=True)
    parser.add_argument('--fixtures',type=Path,nargs='+',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--ai-minimum-fraction',type=float,default=.8)
    parser.add_argument('--human-minimum-unhighlighted-fraction',type=float,default=.9)
    args=parser.parse_args()
    report=replay(args.predictions,args.fixtures,args.output,dict(ai_minimum_fraction=args.ai_minimum_fraction,human_minimum_unhighlighted_fraction=args.human_minimum_unhighlighted_fraction))
    print(json.dumps(dict(documents=report['slices']['all']['documents'],output=str(args.output))))


if __name__=='__main__':main()
