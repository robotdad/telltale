"""Compare retained 200-word Ettin scores without inference or source text."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path


def lines(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]


def summarize(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[f] for f in fields)].append(row)
    result = []
    for key, items in sorted(groups.items()):
        n = len(items); detected = sum(r['flagged'] for r in items)
        result.append(dict(zip(fields, key)) | dict(n=n, detected=detected,
            recall=detected/n, groups=len({r['group'] for r in items})))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    args = parser.parse_args(); root = args.repo
    out = root/'data/experiments/isolated-ai-transfer-v1'
    paths = dict(original_predictions=root/'data/experiments/encoder-ettin-layout-v2/locked-tests/predictions-200-200.jsonl',
                 original_index=root/'data/collections/generated-representative-v2/generated-index.jsonl',
                 new_windows=out/'window-scores.jsonl')
    index = {r['unit_id']: r for r in lines(paths['original_index'])}
    rows = []
    for r in lines(paths['original_predictions']):
        if not r['label']: continue
        info = index[r['unit']]
        view = next((v for v in info['views'] if v['target_words']==200), None)
        if view is None and not info['natural_unit']:
            raise ValueError('Missing nominal-200 view: '+r['unit'])
        words = view['actual_words'] if view else info['actual_words']
        rows.append(dict(cohort='original', id=r['unit'], generator=info['requested_model'], genre=r['genre'],
            split=r['split'], group=r['group'], condition=r['condition'], words=words,
            flagged=r['margin']>=0, score_margin=r['margin'], copying_status='not_applicable',
            length_class='nominal_200' if 180<=words<=220 else 'natural_short' if words<180 else 'other'))
    for r in lines(paths['new_windows']):
        if r['kind']!='ai' or r['split']=='development': continue
        w = r['first_window']
        words = w['actual_words'] if w else 0
        rows.append(dict(cohort='conditional', id=r['id'], generator=r['generator'], genre=r['genre'],
            split=r['split'], group=r['group'], condition=r['condition'], words=words,
            flagged=w['flagged'] if w else None, score=w['score'] if w else None,
            copying_status=r['copying_status'], canonical_words=r['canonical_words'],
            length_class='nominal_200' if 180<=words<=220 else 'natural_short' if w else 'unsupported'))
    result = dict(checkpoint='encoder-ettin-layout-v2-head-200', cutoff=.5,
        selection='Original locked internal/challenge nominal-200 views; new internal/source-challenge first retained window only. Development excluded. No maximum over multiple windows.',
        length_policy='Primary: 180-220 actual words in BOTH cohorts. Natural-short poems/letters reported separately; not exact-200 slices.',
        causal_limit='Different prompts, sources, splits and sampling; observed transfer gap does not isolate human conditioning causally. Copying candidates unadjudicated.',
        source_hashes={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()})
    current_models = {r['generator'] for r in rows if r['cohort']=='conditional'}
    result['primary_generators'] = sorted(current_models)
    result['historical_original_only'] = summarize([r for r in rows if r['generator'] not in current_models], ['generator','length_class'])
    primary = [r for r in rows if r['generator'] in current_models]
    for name, fields in dict(by_model=['cohort','length_class','generator'],
                            by_genre=['cohort','length_class','genre'],
                            by_model_genre=['cohort','length_class','generator','genre'],
                            by_condition=['cohort','length_class','condition'],
                            by_copying=['cohort','length_class','copying_status'],
                            overall=['cohort','length_class']).items():
        result[name] = summarize([r for r in primary if r['flagged'] is not None], fields)
    result['unsupported'] = summarize([r|dict(flagged=False) for r in rows if r['flagged'] is None], ['cohort','generator','genre'])
    (out/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'sample-scores.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    assert len({(r['cohort'],r['id']) for r in rows})==len(rows)
    assert all(180<=r['words']<=220 for r in rows if r['length_class']=='nominal_200')
    def cell(r):
        return f"{r['detected']}/{r['n']} ({r['recall']:.1%})" if r else 'No eligible cases'
    def section(title, field, values):
        text=[f'## {title}', '',f'| {field} | Original complete-work excerpts | Isolated conditional first window |','| --- | ---: | ---: |']
        for value in values:
            pair=[next((r for r in result['by_'+field] if r['cohort']==cohort and r['length_class']=='nominal_200' and r['generator' if field=='model' else field]==value),None) for cohort in ('original','conditional')]
            text.append('| '+value+' | '+' | '.join(cell(r) for r in pair)+' |')
        return text+['']
    genres=['fiction','essays_reviews_memoir_personal_narrative','journalism_reportage','expository','poetry','correspondence']
    report=['# Isolated conditional AI versus original generated writing', '',
        'Recorded 6 December 2026. Metadata-only analysis; no new inference, training, generator calls or threshold changes.', '',
        'Checkpoint: encoder-ettin-layout-v2-head-200, backbone revision 7662476d60abb071a5bd319c9f3074f3072c062d; checkpoint SHA256 32e8fc5eedeb3748935638ac1d27224aa1da3e206f9055a993d2fb248e4c96b8. Original raw margin >= 0 and new score >= 0.5 are the same decision rule.', '',
        result['selection'], '', result['length_policy'], '',
        'Primary comparison includes only the six generators present in BOTH collections. Older original-only cohorts are retained separately in comparison.json. Scores are frozen prior evaluations. Original prose views may begin inside a complete work; new windows begin at the start of a continuation/infill. This position difference is an additional confound.', '',
        result['causal_limit'], '',
        'The original natural poems/letters were often much longer or shorter than 200 words. Restricting both cohorts to 180-220 words leaves small poetry/correspondence baselines; inspect denominators. New prose returns below 180 words are unsupported, not counted as detector misses. Natural short poems/letters stay separate.', '']
    report+=section('By generator','model',sorted(current_models))
    report+=section('By genre','genre',genres)
    report+=['## Joint model and genre results','', 'Every cell is original detected/eligible -> new detected/eligible. Same 180-220-word policy; no full-document maximum.', '',
        '| Generator | Fiction | Essays/memoir | Journalism | Expository | Poetry | Correspondence |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for model in sorted(current_models):
        cells=[]
        for genre in genres:
            pair=[next((r for r in result['by_model_genre'] if r['cohort']==cohort and r['length_class']=='nominal_200' and r['generator']==model and r['genre']==genre),None) for cohort in ('original','conditional')]
            cells.append(' -> '.join(f"{r['detected']}/{r['n']}" if r else 'none' for r in pair))
        report.append('| '+model+' | '+' | '.join(cells)+' |')
    report+=['', '## Additional diagnostics','', 'comparison.json records natural-short outcomes, generator-only historical results, unsupported counts, conditions, copying annotations and source hashes. sample-scores.jsonl supplies IDs, groups, lengths and decisions for every retained comparison row. No text is included.', '',
        'New nominal-200 windows: append 388/668 (58.1%), infill 126/254 (49.6%), prepend 334/509 (65.6%). Condition populations differ; these are descriptive, not paired causal comparisons.', '',
        'Even the frozen no-overlap-flag subset is detected only 540/835 (64.7%). An overlap candidate is not an adjudicated copy; pending annotations are retained. Copying does not account for the entire drop.', '',
        'The six original-current cohorts: 1,337/1,338 (99.93%) nominal-200 detections. Conditional: 848/1,431 (59.26%). Natural-short outputs have different lengths: original 103/103, conditional 209/823 (25.4%). Do not treat that short-form contrast as length-matched.', '',
        'Reproduce: python -m prose_detector backend compare-isolated', '',
        'Interpretation and proposed successor training: ../../../docs/research/isolated-ai-transfer-and-training-2026-12-06.md. This analysis opens the old test results for diagnosis; they cannot become a fresh blind confirmation set for changes chosen from this comparison.', '']
    (out/'REPORT.md').write_text('\n'.join(report),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('overall','by_model','by_genre','by_condition')},indent=2))


if __name__=='__main__':
    main()
