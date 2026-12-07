"""Build a small audited contemporary cohort and resumable brief-based mirrors."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import time
import shutil
from prose_detector.common.storage import ROOT, check
from prose_detector.models.local_model import Ollama

RUN = ROOT / 'experiments/contemporary-v1'


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def build():
    check(20 * 1024 ** 2)
    RUN.mkdir(parents=True, exist_ok=False)
    inventory = ROOT / 'corpus/oanc/metadata-inventory.jsonl'
    rows = [json.loads(s) for s in inventory.read_text().splitlines()]
    selected, decisions, seen_authors, seen_text = [], [], set(), set()
    for collection, limit in [('written_2/non-fiction/OUP', 6), ('written_1/journal/slate', 36)]:
        count = 0
        for r in sorted(rows, key=lambda r: digest(r['document_id'])):
            if collection not in r['archive_member']:
                continue
            authors = {a.casefold().strip() for a in r.get('authors', [])}
            reason = None
            if not authors or authors & seen_authors:
                reason = 'missing author or author already represented'
            if not r.get('publication_dates'):
                reason = 'missing date evidence'
            candidates = []
            if reason is None:
                raw = Path(r['raw_path']).read_text(encoding='utf-8-sig')
                for match in re.finditer(r'\S[\s\S]*?(?=\n\s*\n|\Z)', raw):
                    text = ' '.join(match.group().split())
                    if 130 <= len(text.split()) <= 240 and re.search(r'[.!?][\"\u201d\u2019\x27)]?$', text):
                        if '\ufffd' in text or re.search(r'https?://|click here|click to|copyright', text, re.I):
                            continue
                        if digest(text.casefold()) in seen_text:
                            continue
                        candidates.append((match.start(), match.end(), text))
                if not candidates:
                    reason = 'no intact 130–240 word paragraph under mechanical filters'
            if reason:
                decisions.append({'document_id': r['document_id'], 'decision': 'excluded', 'reason': reason})
                continue
            start, end, text = candidates[len(candidates) // 2]
            selected.append({**r, 'passage': digest(r['document_id'] + str(start))[:16],
                'text': text, 'author': ' | '.join(sorted(authors)), 'author_ids': sorted(authors),
                'work': r['document_id'] if '/slate' in collection else 'OUP:' + '|'.join(sorted(authors)),
                'genre': 'journalistic commentary' if '/slate' in collection else 'nonfiction prose',
                'source_sha256': r['raw_sha256'], 'source_offsets_decoded_chars': [start, end],
                'cleaning': 'whitespace collapse only', 'audit_status': 'pending passage review',
                'provenance_grade': 'B; dated distributed metadata, not independently authenticated manuscript'})
            seen_authors.update(authors)
            seen_text.add(digest(text.casefold()))
            count += 1
            if count >= limit:
                break
    selected.sort(key=lambda r: digest(r['author']))
    n = len(selected)
    for i, r in enumerate(selected):
        r['split'] = 'train' if i < int(n * .6) else 'validation' if i < int(n * .8) else 'test'
    (RUN / 'candidate-manifest.json').write_text(json.dumps(selected, indent=2), encoding='utf-8')
    (RUN / 'screening-decisions.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in decisions), encoding='utf-8')
    (RUN / 'review.txt').write_text('\n\n'.join(f"{r['passage']} | {r['author']} | {r['publication_dates']} | {r['split']}\n{r['text']}" for r in selected), encoding='utf-8')
    print(json.dumps({'candidates': n, 'splits': dict(Counter(r['split'] for r in selected))}))


def generate(endpoint):
    manifest = RUN / 'human-manifest.json'
    rows = json.loads(manifest.read_text(encoding='utf-8'))
    if any(r['audit_status'] != 'accepted for exploratory cohort' for r in rows):
        raise ValueError('Passage review required')
    model = Ollama(endpoint, 'llama3.1:latest')
    # Reserve the entire small run once; check live disk reserve each iteration.
    # Rewalking dependency caches per passage is unnecessarily expensive on Windows.
    check(len(rows) * 2 * 1024 ** 2)
    completed = {}
    logpath = RUN / 'generation-log.jsonl'
    if logpath.exists():
        completed = {r['passage']: r for r in map(json.loads, logpath.read_text().splitlines())}
        manifest_hash = hashlib.sha256(manifest.read_bytes()).hexdigest()
        if any(g['source_manifest_sha256'] != manifest_hash or g['mirror']['digest'] != model.digest for g in completed.values()):
            raise ValueError('Resume manifest or generator revision differs from journal')
    for i, r in enumerate(rows):
        if r['passage'] in completed:
            continue
        if shutil.disk_usage(ROOT).free < 200 * 1024 ** 3 + 2 * 1024 ** 2:
            raise RuntimeError('Free-space reserve reached during generation')
        brief = model.generate('Turn the passage into a factual writing brief of at most 70 words. '
            'State topic, concrete facts, viewpoint and intended register. Do not quote sentences, '
            'name the author, or discuss AI. Output only the brief.\n\n' + r['text'], 9100 + i, 140)
        target = len(r['text'].split())
        prompt = (f'Write one standalone paragraph of {target} words of {r["genre"]} from the following brief. '
                  'Use original sentences. Output only the paragraph, without title, introductory labels or notes.\n\n' + brief['text'])
        mirror = model.generate(prompt, 10100 + i, 380)
        text = ' '.join(mirror['text'].split())
        result = {'passage': r['passage'], 'brief': brief, 'mirror': mirror,
            'normalized_text': text, 'word_count': len(text.split()),
            'source_manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}
        with logpath.open('a', encoding='utf-8') as out:
            out.write(json.dumps(result) + '\n')
        print(f'Generated {i + 1}/{len(rows)}: {r["passage"]}, {len(text.split())} words', flush=True)
    completed = {r['passage']: r for r in map(json.loads, logpath.read_text().splitlines())}
    dataset, rejected = [], []
    for r in rows:
        g = completed[r['passage']]
        text = g['normalized_text']
        human_ngrams = set(zip(*[r['text'].casefold().split()[k:] for k in range(12)]))
        mirror_ngrams = set(zip(*[text.casefold().split()[k:] for k in range(12)]))
        if not 100 <= len(text.split()) <= 300 or g['mirror']['finish'] == 'length' or human_ngrams & mirror_ngrams:
            rejected.append({'passage': r['passage'], 'reason': 'length, truncation or 12-word copy check', 'split': r['split']})
            continue
        dataset.extend([{**r, 'label': 0}, {**r, 'label': 1, 'text': text,
            'generator': g['mirror']['model'], 'generator_digest': g['mirror']['digest']}])
    (RUN / 'dataset.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in dataset), encoding='utf-8')
    (RUN / 'pair-exclusions.json').write_text(json.dumps(rejected, indent=2), encoding='utf-8')
    print(json.dumps({'dataset_rows': len(dataset), 'excluded_pairs': rejected}), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['build', 'generate'])
    p.add_argument('--endpoint', default='http://127.0.0.1:11543')
    args = p.parse_args()
    build() if args.command == 'build' else generate(args.endpoint)
