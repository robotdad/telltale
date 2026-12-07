"""Offline sentence-aligned capacity audit; never select/freeze or rewrite a cohort."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA
from prose_detector.common.passage_boundaries import sentence_end
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants
from prose_detector.review import returned_works as rw
from prose_detector.review.generated_collection import GENRES, LABELS, save, save_lines

OUT = rw.PUBLIC/'extraction-capacity'
TARGETS = (200, 500, 1000)
QUOTAS = dict(zip(GENRES, (250, 250, 200, 100, 100, 100)))


def windows(text, target):
    """Maximum two disjoint sentence windows in the existing +/-10% band.

    Optimize count first, then closeness to nominal size, then earliest positions.
    This describes capacity, not actual sample admission. Raw text stays intact.
    """
    tokens = list(re.finditer(r'\S+', text))
    ends = [i+1 for i, token in enumerate(tokens) if sentence_end(token.group())]
    intervals = []
    low, high = target*9//10, target*11//10
    for start in [0]+ends:
        a, b = bisect_left(ends, start+low), bisect_right(ends, start+high)
        intervals.extend((start, end) for end in ends[a:b])
    if not intervals:
        return []
    intervals.sort()
    def score(pair):
        a, b = pair
        return (abs(b-a-target), a, b)
    starts = [a for a, _ in intervals]
    suffix = [None]*len(intervals)
    for i in range(len(intervals)-1, -1, -1):
        suffix[i] = min([intervals[i], suffix[i+1]], key=score) if i+1 < len(intervals) else intervals[i]
    best_pair = None
    best_score = None
    for first in intervals:
        index = bisect_left(starts, first[1])
        if index == len(intervals):
            continue
        second = suffix[index]
        pair_score = (score(first)[0]+score(second)[0], first[0], second[0], first[1], second[1])
        if best_score is None or pair_score < best_score:
            best_score, best_pair = pair_score, [first, second]
    chosen = best_pair or [min(intervals, key=score)]
    result = []
    for start, end in chosen:
        a, b = tokens[start].start(), tokens[end-1].end()
        result.append({'word_offsets': [start, end], 'character_offsets': [a, b],
                       'actual_words': end-start, 'sha256': rw.digest(text[a:b])})
    return result


def human_baseline():
    path = LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl'
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    groups = []
    for genre in GENRES:
        subset = [r for r in rows if r['genre'] == genre]
        labelled, in_band, ranges = {}, {}, {}
        for target in TARGETS:
            actual = [v['actual_words'] for r in subset for v in r['variants'] if v['target_words'] == target]
            labelled[str(target)] = len(actual)
            in_band[str(target)] = sum(.9*target <= n <= 1.1*target for n in actual)
            ranges[str(target)] = [min(actual), max(actual)] if actual else None
        groups.append({'genre': genre, 'selected_units': len(subset), 'frozen_nominal_views': labelled,
                       'views_within_nominal_band': in_band, 'actual_word_ranges': ranges,
                       'natural_units': sum(not r['variants'] for r in subset)})
    return {'collection': 'fixed-human-1000-v1', 'human_file_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'selected_units': len(rows), 'groups': groups, 'modified': False}


def audit():
    bank = {r['assignment_id']: r for r in rw.load_bank(require_complete=True)}
    config = rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json')
    rows, works = rw.collect(bank=bank, models=config['models'])
    human = human_baseline()
    counts, returned, natural = defaultdict(Counter), Counter(), Counter()
    witnesses = []
    nested_bands = defaultdict(Counter)
    for row in rows:
        model, genre = row['model_key'], row['genre']
        returned[(model, genre)] += 1
        if genre in ('poetry', 'correspondence'):
            natural[(model, genre)] += 1
            continue
        _, text = works[row['review_id']]
        for target in TARGETS:
            spans = windows(text, target)
            counts[(model, genre)][str(target)] += len(spans)
            for i, span in enumerate(spans):
                a, b = span['character_offsets']
                root = text[a:b]
                nested = approximate_variants(root) if target == 1000 else []
                # Human extraction uses normalized prose. Counts here preserve raw output
                # and apply the same sentence-end rule; no headings/sections are removed.
                nested_meta = [{k: v[k] for k in ('target_words', 'actual_words', 'within_nominal_band', 'segment_text_offsets', 'sha256')}
                               for v in (nested or [])]
                for v in nested_meta:
                    if v['within_nominal_band']:
                        nested_bands[(model, genre)][str(v['target_words'])] += 1
                witnesses.append({'model_key': model, 'assignment_id': row['assignment_id'], 'split': row['split'],
                                  'genre': genre, 'target_words': target, 'candidate_number': i+1,
                                  'parent_text_sha256': row['text_sha256'], 'prompt_sha256': row['prompt_sha256'],
                                  **span, 'nested_views': nested_meta,
                                  'capacity_witness_only': True, 'selected_for_training': False})
    groups, models = [], []
    for model in config['models']:
        mg = []
        for genre in GENRES:
            group = {'model_key': model, 'genre': genre, 'returned_works': returned[(model, genre)],
                     'selected_unit_target': QUOTAS[genre], 'natural_units': natural[(model, genre)],
                     'view_capacity': {str(t): counts[(model, genre)][str(t)] for t in TARGETS},
                     'nested_in_band_from_1000_roots': {str(t): nested_bands[(model, genre)][str(t)] for t in TARGETS}}
            mg.append(group)
            groups.append(group)
        natural_total = sum(g['natural_units'] for g in mg)
        capacity = {str(t): sum(g['view_capacity'][str(t)] for g in mg) for t in TARGETS}
        capped = {str(t): sum(min(g['selected_unit_target'], g['view_capacity'][str(t)]) if g['genre'] not in ('poetry','correspondence')
                             else min(g['selected_unit_target'], g['natural_units']) for g in mg) for t in TARGETS}
        models.append({'model_key': model, 'requested_model': config['models'][model], 'returned_works': sum(g['returned_works'] for g in mg),
                       'prose_capacity': capacity, 'whole_poems_and_letters': natural_total,
                       'uncapped_units_including_natural': {str(t): capacity[str(t)]+natural_total for t in TARGETS},
                       'genre_capped_units_including_natural': capped,
                       'shortfall_to_1000_by_length': {str(t): 1000-capped[str(t)] for t in TARGETS}})
    summary = {'audited_at': rw.now(), 'collection': config['collection_id'], 'responses_observed': len(rows),
               'planned': len(config['models'])*len(bank), 'maximum_passages_per_work_per_length': 2,
               'method': 'Maximum two disjoint raw source-contiguous sentence-aligned windows per prose work, within existing +/-10% diagnostic bands; closest nominal lengths break ties. No style/fidelity filtering, no text changes, no selected cohort/freeze.',
               'capacity_not_selection': True,
               'length_arms_independent': True,
               'counting_warning': '200/500/1000 capacities are alternative length-specific arms. Do not sum them or combine all witness windows as one cohort. The 1000-root witnesses have nested lower views; all views stay with their parent work/split.',
               'natural_form_policy': 'Poems and letters remain whole natural-length units, not cut into 200/500/1000 windows.',
               'human_comparison': 'Frozen human nominal labels include retained out-of-band views. Both nominal and in-band counts are reported; the human collection is unchanged.',
               'implementation_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               'human_freeze_manifest_sha256': hashlib.sha256((REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json').read_bytes()).hexdigest(),
               'brief_bank_sha256': rw.read_json(REPO_ROOT/'data/generation-plan/representative-v2/brief-bank-freeze.json')['prompt_bank_sha256'],
               'models': models, 'groups': groups, 'human': human}
    save_lines(OUT/'capacity-witnesses.jsonl', witnesses)
    save(OUT/'summary.json', summary)
    render(summary)
    return summary


def render(s):
    lines = ['# Extractable length-view capacity', '', f"Snapshot: {s['audited_at']}; {s['responses_observed']} returned works of {s['planned']} planned.", '',
             s['method'], '', s['counting_warning'], '', s['natural_form_policy'], '',
             'The diagnostic bands are 180–220, 450–550 and 900–1,100 words. They classify approximate-length capacity; they do not reject short/out-of-band works. Raw headings remain in contiguous windows; no text is stitched across omissions.', '',
             '## Capacity by model and genre', '', 'Cells show **200 / 500 / 1,000-word capacities**, with at most two disjoint passages per work at each length.', '',
             '| Model | Fiction | Essays/reviews/personal | Journalism | Expository | Whole poems | Whole letters |',
             '| --- | --- | --- | --- | --- | ---: | ---: |']
    lookup = {(g['model_key'], g['genre']): g for g in s['groups']}
    for m in s['models']:
        model = m['model_key']
        values = [' / '.join(str(lookup[(model,g)]['view_capacity'][str(t)]) for t in TARGETS) for g in GENRES[:4]]
        values += [str(lookup[(model,g)]['natural_units']) for g in GENRES[4:]]
        lines.append('| '+model+' | '+' | '.join(values)+' |')
    human = {g['genre']: g for g in s['human']['groups']}
    vals = [' / '.join(str(human[g]['frozen_nominal_views'][str(t)]) for t in TARGETS) for g in GENRES[:4]]
    vals += [str(human[g]['natural_units']) for g in GENRES[4:]]
    lines += ['| **Frozen human nominal views** | '+' | '.join(vals)+' |', '',
              '## Comparison with 1,000 selected units per model', '',
              'The target is 250 fiction + 250 essays/reviews/personal + 200 journalism + 100 expository passages, plus 100 whole poems and 100 whole letters. These columns cap each genre at its existing target; surplus fiction cannot erase a journalism shortage.', '',
              '| Model | Returned works | Prose capacity 200 / 500 / 1,000 | Natural units | Genre-capped units 200 / 500 / 1,000 | Shortfall 200 / 500 / 1,000 |',
              '| --- | ---: | --- | ---: | --- | --- |']
    for m in s['models']:
        def triple(key): return ' / '.join(str(m[key][str(t)]) for t in TARGETS)
        lines.append(f"| {m['model_key']} | {m['returned_works']} | {triple('prose_capacity')} | {m['whole_poems_and_letters']} | {triple('genre_capped_units_including_natural')} | {triple('shortfall_to_1000_by_length')} |")
    lines += ['| **Frozen human collection** | **1,000 selected units** | **800 / 800 / 800 nominal views** | **200** | **1,000 / 1,000 / 1,000 nominal** | **0 / 0 / 0 nominal** |', '',
              'The 1,000-word column is the closest comparison to the human design: its prose roots can supply nested shorter views. The shorter-length columns describe alternative cohorts; they do not promise one shared 1,000-unit cohort with all three lengths.', '',
              '## Frozen human length details', '', 'All frozen human units/views remain unchanged, including the existing out-of-band views.', '',
              '| Genre | Frozen units | Nominal views 200 / 500 / 1,000 | Within-band frozen views 200 / 500 / 1,000 |',
              '| --- | ---: | --- | --- |']
    for g in s['human']['groups']:
        lines.append('| '+g['genre']+' | '+str(g['selected_units'])+' | '+' / '.join(str(g['frozen_nominal_views'][str(t)]) for t in TARGETS)+' | '+' / '.join(str(g['views_within_nominal_band'][str(t)]) for t in TARGETS)+' |')
    lines += ['', 'Human prose view ranges: '+ '; '.join(str(t)+': '+str(min(g['actual_word_ranges'][str(t)][0] for g in s['human']['groups'] if g['actual_word_ranges'][str(t)]))+'–'+str(max(g['actual_word_ranges'][str(t)][1] for g in s['human']['groups'] if g['actual_word_ranges'][str(t)])) for t in TARGETS)+'.', '',
              'Coordinates, parent hashes and candidate hashes are in `capacity-witnesses.jsonl`, without text. Counts are extraction capacity, not final admission, independent source counts, training use, or a frozen generated selection.',
              'Pending Opus/Luna works are not extrapolated. Refresh this audit after they return.', '']
    (OUT/'REPORT.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    s = audit()
    print(json.dumps({'responses_observed': s['responses_observed'], 'models': s['models']}), flush=True)


if __name__ == '__main__': main()
