"""Independent, deterministic sampling and cross-split duplication audit.

This prepares evidence for actual reading; it never approves semantic fidelity.
"""
from collections import Counter, defaultdict
import hashlib
import json
import re
from prose_detector.common.storage import ROOT
from prose_detector.training.train_study import normalized_window
from prose_detector.generation.generate_matched_study import load_assignments


def main():
    root = ROOT/'experiments/substantive-v3/frozen'
    humans = load_assignments(root,[json.loads(line) for line in (root/'humans.jsonl').read_text().splitlines()])
    by_id = {r['id']: r for r in humans}
    accepted = {}
    failures = Counter()
    for family in ['qwen', 'llama', 'granite']:
        path = root/'generation'/f'{family}.jsonl'
        if not path.exists():
            continue
        for line in path.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if row['validation']['accepted_automatically']:
                accepted.setdefault((family, row['parent_id']), row)
            else:
                failures.update(family+':'+p for p in row['validation']['problems'])
    strata = defaultdict(list)
    rows = list(humans)
    for (family, parent), record in accepted.items():
        human = by_id[parent]
        rows.append({'id': parent+'::'+family, 'split': human['split'], 'text': record['result']['text']})
    for family in ['qwen','llama','granite']:
        for human in humans:
            if family != 'granite' or human['split'] in {'test','source_holdout'}:
                strata[(family,human['genre'])].append(human)
    sample = []
    for stratum, candidates in sorted(strata.items()):
        candidates.sort(key=lambda human: hashlib.sha256((stratum[0]+human['id']+'fidelity42').encode()).hexdigest())
        for human in candidates[:4]:
            record = accepted.get((stratum[0],human['id']))
            if record is None:
                continue
            sample.append({'parent_id': human['id'], 'family': stratum[0], 'genre': human['genre'],
                'split': human['split'], 'brief': human['brief'], 'discourse_mode': human['discourse_mode'],
                'human_text': human['text'], 'generated_text': record['result']['text'],
                'generated_sha256': hashlib.sha256(record['result']['text'].encode()).hexdigest()})
    (root/'generation-comparability-sample.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in sample), encoding='utf-8')
    # Inverted index avoids comparing all pairs. Shared boilerplate matters only
    # when it covers >=80% of the smaller normalized first-150-word window.
    postings = defaultdict(list)
    grams_by_row = []
    near = []
    for index, row in enumerate(rows):
        words = re.findall(r'\w+', normalized_window(row['text']).casefold())
        grams = {tuple(words[i:i+5]) for i in range(len(words)-4)}
        shared = Counter(previous for gram in grams for previous in postings[gram])
        for previous, count in shared.items():
            denominator = min(len(grams), len(grams_by_row[previous]))
            if denominator and count/denominator >= .8 and rows[previous]['split'] != row['split']:
                near.append({'ids':[rows[previous]['id'], row['id']], 'shared_fraction': count/denominator})
        for gram in grams:
            postings[gram].append(index)
        grams_by_row.append(grams)
    receipt = {'human_count':len(humans), 'accepted_generations':len(accepted),
        'text_set_sha256':hashlib.sha256(json.dumps(sorted((r['id'],r['text']) for r in rows),ensure_ascii=True).encode()).hexdigest(),
        'counts':dict(Counter(family for family, _ in accepted)), 'sample_count':len(sample),
        'generation_failure_counts':dict(failures), 'cross_split_near_duplicates':near,
        'method':'At least 80% shared distinct five-word shingles in the smaller normalized 150-word window; not semantic equivalence',
        'sample_sha256':hashlib.sha256((root/'generation-comparability-sample.jsonl').read_bytes()).hexdigest()}
    (root/'generation-duplication-audit.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))


if __name__ == '__main__':
    main()
