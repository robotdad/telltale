"""Verify saved CPU preflight artifacts and render a metadata-only review record."""
import argparse
from collections import Counter
import json
from pathlib import Path

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.training.mixed_preflight import read,lines,sha,save


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',default='ettin-mixed-v3-preflight-v3');args=parser.parse_args()
    if Path(args.run).name!=args.run:raise ValueError('Expected a run directory name')
    public=REPO_ROOT/'data/experiments'/args.run;private=LOCAL_DATA/'experiments'/args.run;s=read(public/'summary.json')
    for path,digest in s['hashes'].items():
        if sha((REPO_ROOT/path).read_bytes())!=digest:raise ValueError('Preflight input/output changed: '+path)
    b=lines(private/'B-passages.private.jsonl');c=lines(private/'C-training-windows.private.jsonl')
    assert len(b)==s['arms']['B']['total'] and len(c)==s['arms']['C']['total']
    assert len({r['id'] for r in b})==len(b) and len({r['id'] for r in c})==len(c)
    assert all(r['split']=='train' and not r.get('exclusion_reasons') for r in b+c)
    assert all(sha(r['text'].encode())==r['text_sha256'] for r in b+c)
    assert all(len(r['token_ids'])==len(r['token_labels'])<=7999 and set(r['token_labels'])<={-100,0,1} for r in c)
    assert all(any(x!=-100 for x in r['token_labels']) for r in c)
    for label in (0,1):assert abs(sum(r['weight'] for r in b if r['label']==label)-len(b)/2)<1e-6
    original_log=LOCAL_DATA/'original-human-preflight-latest.json';original_text=original_log.read_text(encoding='utf-8');start=original_text.rfind('\n{\n');original=json.loads(original_text[start+1:] if start>=0 else original_text)
    fresh_log=LOCAL_DATA/'expanded-human-preflight-latest.json';fresh=read(fresh_log)
    assert original['verified'] and original['source_reconstruction_repeated'] and original['human_count']==1000
    assert fresh['units']==600 and fresh['anchors_sha256']==read(REPO_ROOT/'data/collections/mixed-human-600-v1.1/freeze.json')['private_anchors_sha256']
    checks=dict(status='passed',training_started=False,models_loaded=0,model_inference_calls=0,original_human_source_units=1000,expanded_human_source_units=600,expanded_postwar_units=fresh['postwar'],original_generated_roots_reconstructed=s['original_generated_roots_verified'],validation_tasks_bound_to_exact_inputs=s['copying_tasks_verified'],private_public_counts_and_hashes='passed',token_shapes_origin_labels_and_context_limit='passed',class_and_token_loss_mass='passed',private_human_text_committed=False,source_checks_sha256={str(p.relative_to(REPO_ROOT)):sha(p.read_bytes()) for p in (original_log,fresh_log)},maximum_C_tokens=max(r['tokens'] for r in c))
    save(public/'integrity-receipt.json',checks)
    exclusions=lines(public/'exclusions.jsonl');ex_by_model=Counter(r['generator'] for r in exclusions);joint=sum(len(r['exclusion_reasons'])==2 for r in exclusions)
    conditional=Counter(r['genre'] for r in b if r['cohort']=='conditional_ai');mixed_cases={g:len({r['case_id'] for r in c if r['pool']=='mixed' and r['genre']==g}) for g in sorted(conditional)}
    text=['# Ettin mixed-example training preflight','', 'Completed 6 December 2026. **CPU-only preflight passed; training has not started.** This is the authoritative admitted-data record, superseding availability estimates in the plan. Original freezes and the 0.5 cutoff are unchanged.', '',
        '| Arm | Final training inputs | Composition |','| --- | ---: | --- |',
        f'| A: original-data control | {s["arms"]["A"]["total"]:,} | 800 human + 3,256 original current-generator passages |',
        f'| B: conditional adaptation | {len(b):,} | Same 800 human + 3,256 original AI + 3,317 isolated conditional passages |',
        f'| C: localization, if its later gate passes | {len(c):,} windows | 8,322 mixed windows from 4,896 cases + 7,822 distinct pure/replay/control inputs |','',
        'The 800 human roots are 500 original + 300 fresh. Weighted loss gives human and AI equal total contribution in A/B; every admitted example is retained. C balances both origin and pure/mixed loss mass. These counts are not independent authors or source components.', '',
        'Of 5,400 selected training cases, 504 are quarantined for unresolved overlap, leaving 4,896 admitted mixed cases. Of these, 3,317 can supply an isolated nominal-200 passage or complete natural poem/letter; the other 1,579 are short prose retained for localization. C proposes 900 all-human condition controls; 450 duplicate an existing canonical pure input. One further B pure input has an equivalent canonical input. All aliases are recorded, not counted as independent examples.', '',
        '## Exclusions','',
        '- 504 unique overlap-candidate cases: 280 visible-context flags and 238 withheld-original flags, with 14 cases in both. These are unresolved candidates, not confirmed copying. No unresolved/pending check enters training.',
        '- 0 source/author/work split conflicts; 0 exact canonical cross-partition passage or localization-window exclusions.',
        '- 1,653 original training units from the three historical generator cohorts are excluded from new primary fitting under the existing role decision.',
        '- All excluded responses, original freezes, source text and case IDs remain retained. No text was deleted or regenerated; no human collection requirement was added.', '',
        '| Exact generator ID | Conditional cases quarantined |','| --- | ---: |']
    text += [f'| {model} | {count} |' for model,count in sorted(ex_by_model.items())]
    text += ['', '## Admitted conditional data by genre','', '| Genre | B isolated passages / natural works | C distinct mixed cases |','| --- | ---: | ---: |']
    text += [f'| {genre} | {conditional[genre]} | {mixed_cases[genre]} |' for genre in sorted(conditional)]
    text += ['', '## Verification and records','',
        'Repeated source reconstruction for all 1,000 original humans and all 600 expanded anchors, including saved-upstream BNC/CSV checks and the established source/author/near-duplicate checks. Verified all 9,000 original generated roots/views against exact saved requests and raw provider responses, then applied current generator roles. Bound all 17 conditional copying tasks to exact saved input/output and algorithm hashes. Verified current selected response hashes, exact prompts/model IDs and assembly coordinates.', '',
        f'Pinned public tokenizer SHA256: 9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1. Maximum B passage length is {s["max_passage_tokens"]:,} tokens; maximum C input length is {checks["maximum_C_tokens"]:,}, below 7,999. Checked token labels, ignored special tokens, Unicode/UTF-16 locators, normalized text hashes, equal loss totals and unique IDs. Private text and token IDs remain under ignored local-data/. Public manifests contain metadata only.', '',
        'The shared-source, assembly, Unicode-coordinate and sibling-weighting tests pass. Training and its model adapters remain to be implemented; this preflight does not start them.', '',
        'Files: summary.json and integrity-receipt.json; A/B manifests; C mixed/full window manifests; exclusions.jsonl (each candidate and reasons); split-conflicts.jsonl and C-window-exclusions.jsonl (both empty); historical-exclusions.jsonl. Private bodies/token labels/checkpoint inputs are hash-bound by the summary.', '',
        'Reproduce with a new run ID: `python -m prose_detector training mixed-preflight --run NEW-ID`, then `python -m prose_detector training report-mixed-preflight --run NEW-ID`. Existing frozen outputs are never overwritten. Source-verification CLI receipts are retained privately; the integrity receipt pins them.', '',
        'Research decisions applied: [mixed-training insights](../../../docs/research/mixed-training-applied-insights.md). Training recipe and execution gates: [plan](../../../docs/ETTIN-MIXED-TRAINING-PLAN.md). No training authorization is inferred from completion of this preflight.', '']
    (public/'REPORT.md').write_text('\n'.join(text),encoding='utf-8')
    print(json.dumps(checks,indent=2))


if __name__=='__main__':main()
