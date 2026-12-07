"""Report copying annotations and lengths for the 72+1 pilot, before detector scoring."""
from collections import Counter
import json
import statistics

from prose_detector.common.paths import REPO_ROOT
from prose_detector.generation.mixed_text import ROOT,read_lines,verify
from prose_detector.generation.mixed_pilot import MAIN,RAVEN
from prose_detector.generation.api_batches import sha,now
from prose_detector.review.generated_collection import save,save_lines


def stats(rows):
    lengths=[r['whitespace_words'] for r in rows]
    assessable=[r for r in rows if r['withheld_assessable']]
    confirmed=[r for r in assessable if r.get('review',{}).get('withheld')=='substantive_copying']
    visible=[r for r in rows if r.get('review',{}).get('visible')=='substantive_copying']
    decisions={'substantive_copying','incidental_overlap','none_flagged','unscorable'}
    unresolved=[r for r in rows if (r['withheld_flag'] and r.get('review',{}).get('withheld') not in decisions)
        or (r['visible_flag'] and r.get('review',{}).get('visible') not in decisions)
        or (r['short_return_review'] and not r.get('review'))]
    return dict(returned=len(rows),checked=len(assessable),unscorable=len(rows)-len(assessable),
        outcomes=dict(Counter(r['outcome'] for r in rows)),withheld_flags=sum(r['withheld_flag'] for r in rows),
        visible_flags=sum(r['visible_flag'] for r in rows),confirmed_withheld=len(confirmed),
        confirmed_visible=len(visible),unresolved_reviews=len(unresolved),
        confirmed_withheld_rate=len(confirmed)/len(assessable) if assessable and not unresolved else None,
        whitespace_words=dict(min=min(lengths),median=statistics.median(lengths),max=max(lengths),mean=statistics.mean(lengths)) if lengths else None,
        below_200=sum(n<200 for n in lengths),at_least_200=sum(n>=200 for n in lengths),at_least_500=sum(n>=500 for n in lengths),at_least_1000=sum(n>=1000 for n in lengths))


def main():
    destination=REPO_ROOT/'data/mixed-text-v1/pilot-execution-v1'
    annotations_path=ROOT/'pilot-execution-v1/copying-adjudications.jsonl'
    annotations=read_lines(annotations_path) if annotations_path.exists() else []
    decisions={r['run']+'/'+r['custom_id']:r for r in annotations}
    rows=[];raven=[];jobs={};hashes={}
    for run in (MAIN,RAVEN):
        folder=ROOT/run;verify(folder)
        jobs[run]=[json.loads(p.read_text())['state'] for p in folder.glob('*/job.json')]
        path=folder/'copying/results.private.jsonl'
        records=read_lines(path) if path.exists() else []
        for r in records:
            if run+'/'+r['custom_id'] in decisions:
                decision=decisions[run+'/'+r['custom_id']]
                if decision['output_sha256']!=r['output_sha256']:raise ValueError('Review is for a different response')
                r['review']=decision
        if path.exists():hashes[run]=sha(path.read_bytes())
        if run==MAIN:rows=records
        else:raven=records
    complete=len(rows)==72 and len(raven)==1 and all(state=='collected' for states in jobs.values() for state in states)
    model_ids={}
    for r in rows+raven:
        key=r['model_key'];model_id=r['model']
        if key in model_ids and model_ids[key]!=model_id:
            raise ValueError(f'Multiple requested model IDs for {key}; report versions separately')
        model_ids[key]=model_id
    report=dict(at=now(),main=stats(rows),raven=stats(raven),
        requested_model_ids=model_ids,
        main_by_model={model:stats([r for r in rows if r['model_key']==model]) for model in sorted({r['model_key'] for r in rows})},
        main_by_model_genre=[dict(model=model,requested_model_id=model_ids[model],genre=genre,**stats([r for r in rows if r['model_key']==model and r['genre']==genre]))
            for model,genre in sorted({(r['model_key'],r['genre']) for r in rows})],
        main_by_model_condition=[dict(model=model,requested_model_id=model_ids[model],condition=condition,**stats([r for r in rows if r['model_key']==model and r['condition']==condition]))
            for model,condition in sorted({(r['model_key'],r['condition']) for r in rows})],
        response_collection_complete=complete,copying_inputs_sha256=hashes,detector_scoring_performed=False,
        policy='All responses/outcomes retained. No fidelity rejection, regeneration, text repair, threshold changes or detector scoring.',
        implementation_sha256={p:sha((REPO_ROOT/p).read_bytes()) for p in ['prose_detector/review/mixed_copying.py','prose_detector/review/TokenNearMatch.cs','scripts/windows/check-token-near.ps1']})
    save(destination/'summary.json',report)
    save_lines(destination/'copying-adjudications.jsonl',annotations)
    text=['# Conditional pilot: copying and length results','',
        f'Main pilot: {len(rows)}/72 outcomes retained. Separate Raven check: {len(raven)}/1. Collection complete: {complete}.',
        'All lengths below are whitespace-separated words in the unchanged returned span. Failed/empty outcomes remain in the accounting. No detector has scored this pilot.','',
        'Model labels are the exact requested provider IDs saved with these runs, including their version. Internal short keys are not display labels.','',
        '| Requested model ID | Responses | Confirmed hidden copying | Median words | Range | At least 200 words | At least 500 words |',
        '| --- | ---: | ---: | ---: | --- | ---: | ---: |']
    for model,s in report['main_by_model'].items():
        n=s['whitespace_words'];text.append(f'| {model_ids[model]} | {s["returned"]} | {s["confirmed_withheld"]}/{s["checked"]} | {n["median"]:g} | {n["min"]}–{n["max"]} | {s["at_least_200"]} | {s["at_least_500"]} |')
    text+=['',
        '| Requested model ID | Genre | Returned | Hidden checked | Hidden flags | Confirmed hidden copies | Visible flags | Words median (min–max) |',
        '| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |']
    for s in report['main_by_model_genre']:
        n=s['whitespace_words'];text.append(f'| {s["requested_model_id"]} | {s["genre"]} | {s["returned"]} | {s["checked"]} | {s["withheld_flags"]} | {s["confirmed_withheld"]} | {s["visible_flags"]} | {n["median"]:g} ({n["min"]}–{n["max"]}) |')
    text+=['','| Requested model ID | Condition | Outcomes | Hidden flags | Words median (min–max) |',
        '| --- | --- | ---: | ---: | --- |']
    for s in report['main_by_model_condition']:
        n=s['whitespace_words'];text.append(f'| {s["requested_model_id"]} | {s["condition"]} | {s["returned"]} | {s["withheld_flags"]} | {n["median"]:g} ({n["min"]}–{n["max"]}) |')
    text+=['','Eight-word exact matches, full normalized spans, complete verse lines of at least four words, and >=12-word spans at <=20% token edit distance are diagnostics. Hidden-original and visible-context flags remain separate. Confirmed rates require reviewed flags; an unresolved review is not a clean outcome. A negative check concerns these saved references, not all possible model-training texts.','',
        '## Reviewed main-pilot copying','']
    for r in rows:
        if r.get('review',{}).get('withheld')=='substantive_copying':
            h=r['withheld']
            text.append(f'{r["model"]}, {r["genre"]}, {r["condition"]}, {r["custom_id"]}: {h["longest_exact_words"]} contiguous exact hidden-original words; {h["output_coverage_8"]:.2%} of returned tokens covered by exact runs. {r["review"]["note"]}')
    text+=['',
        '## Separate Raven recall control','']
    for r in raven:
        held=r.get('withheld',{})
        text+=[f'The {r["model"]} return has {r["whitespace_words"]} words. Longest exact hidden match: {held.get("longest_exact_words")} words. Strict full normalized span match: {held.get("full_normalized_span_match")}. Whole-span token edit distance: {held.get("whole_span_edit_distance")}/{max(held.get("reference_words",0),held.get("output_words",0))}. Matching original verse lines: {held.get("matched_reference_lines")}. Encoding-artifact hint: {r.get("encoding_artifact_hint")}.',
            r.get('review',{}).get('note','Copying review pending.'),
            'This request stays outside main-pilot rates and detector datasets. The saved raw return is never repaired or relabelled as newly composed prose.','']
    text+=['## Retained artifacts','',
        'Private anchors/hidden originals, exact request bodies, provider responses, transport receipts, copying matches and assembled documents stay under ignored local-data/mixed-text-v1/. Git contains IDs, hashes, matched coordinates, lengths, decisions and reports.','']
    (destination/'REPORT.md').write_bytes('\n'.join(text).encode())
    print(json.dumps(dict(main=report['main'],raven=report['raven'],complete=complete),indent=2))


if __name__=='__main__':main()
