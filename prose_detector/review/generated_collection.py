"""Collection-wide Jev annotations, length/form tables and a bounded spot queue."""
import argparse
from contextlib import contextmanager
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import time

from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA
from prose_detector.generation.brief_documents import load_bank, digest
from prose_detector.review import returned_works as rw

PUBLIC = rw.PUBLIC/'full-collection'
PRIVATE = rw.PRIVATE/'full-collection'
GENRES = ['fiction', 'essays_reviews_memoir_personal_narrative', 'journalism_reportage',
          'expository', 'poetry', 'correspondence']
LABELS = ['Fiction', 'Essays/personal/reviews', 'Journalism', 'Expository', 'Poetry', 'Correspondence']
POLICY = {'purpose': 'diagnostic_annotations_only', 'primary_dimensions': ['requested_genre', 'requested_form', 'form_delivery'],
          'fidelity': 'secondary_annotation_only', 'reject_samples': False, 'regenerate_samples': False,
          'train_models': False, 'other_reviewer_models': [], 'spot_check_max_works': 6,
          'spot_check_selection': 'One per genre; prioritize non-yes form, then low Jev form confidence. No fidelity-based selection.',
          'reviewer': rw.MODEL, 'question_set': 'Unchanged from the 108-work pilot; reuse identical cached decisions.'}


def replace_report(temporary, destination):
    """Tolerate transient Windows report-reader locks without losing receipts."""
    for attempt in range(8):
        try:
            temporary.replace(destination)
            return
        except OSError:
            if attempt == 7:
                raise
            time.sleep(min(.25*2**attempt, 2))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    replace_report(temporary, path)


def save_lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix+'.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    replace_report(temporary, path)


def prepare():
    bank = {r['assignment_id']: r for r in load_bank(require_complete=True)}
    config = rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json')
    rows, works = rw.collect(bank=bank, models=config['models'])
    # Only this private request preparation touches full work text. No text is printed.
    for r in rows:
        path = rw.PRIVATE/'items'/r['review_id']/'request.json'
        brief, text = works[r['review_id']]
        body = rw.payload(brief, text)
        if path.exists():
            if rw.read_json(path) != body:
                raise ValueError('A prior review has different inputs; preserve it and version the question set')
        else:
            save(path, body)
    save_lines(PUBLIC/'returned-manifest.jsonl', rows)
    save(PUBLIC/'policy.json', POLICY)
    source = Path(__file__).read_bytes()
    snapshot = PRIVATE/'source-snapshots'/(hashlib.sha256(source).hexdigest()+'.py')
    if not snapshot.exists():
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_bytes(source)
    save(PUBLIC/'scope.json', {'prepared_at': rw.now(), 'planned': len(bank)*len(config['models']),
                             'returned': len(rows), 'models': config['models'],
                             'planned_by_genre': dict(Counter(r['genre'] for r in bank.values())),
                             'question_sha256': digest(json.dumps(rw.QUESTIONS, sort_keys=True)),
                             'brief_bank_sha256': rw.read_json(REPO_ROOT/'data/generation-plan/representative-v2/brief-bank-freeze.json').get('prompt_bank_sha256'),
                             'implementation_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    return rows


def load_rows():
    return [json.loads(line) for line in (PUBLIC/'returned-manifest.jsonl').read_text(encoding='utf-8').splitlines()]


def saved_result(row):
    path = rw.PRIVATE/'items'/row['review_id']/'result.json'
    if not path.exists():
        return None
    result = rw.read_json(path)
    if result.get('text_sha256') != row['text_sha256'] or result.get('prompt_sha256') != row['prompt_sha256']:
        raise ValueError('Review receipt hash does not match generation')
    if result['status'] == 'reviewed':
        rw.validate_response({'model': result['reported_model'], 'answers': result['answers'], 'usage': result['usage']})
    return result


def make_group(rows, results, planned):
    reviewed = [results[r['review_id']] for r in rows if r['review_id'] in results and results[r['review_id']]['status'] == 'reviewed']
    words = [r['words'] for r in rows]
    return {'planned': planned, 'returned': len(rows), 'missing_generation': planned-len(rows),
            'words': rw.distribution(words) if words else None,
            'at_least_words': {str(n): sum(w >= n for w in words) for n in (200, 500, 1000)},
            'reviewed': len(reviewed), 'review_errors': sum(results.get(r['review_id'], {}).get('status') == 'error' for r in rows),
            'form': dict(Counter(r['answers']['form']['choice'] for r in reviewed)),
            'form_confidence_median': median(r['answers']['form']['confidence'] for r in reviewed) if reviewed else None,
            'task': dict(Counter(r['answers']['assignment']['choice'] for r in reviewed)),
            'complete_work': dict(Counter(r['answers']['complete_work']['choice'] for r in reviewed)),
            'outcomes': dict(Counter(r['outcome'] for r in rows))}


def report(rows=None, results=None):
    rows = load_rows() if rows is None else rows
    scope = rw.read_json(PUBLIC/'scope.json')
    if results is None:
        results = {r['review_id']: value for r in rows if (value := saved_result(r)) is not None}
    by_group = defaultdict(list)
    for r in rows:
        by_group[(r['model_key'], r['genre'])].append(r)
    groups = []
    for model in scope['models']:
        for genre in GENRES:
            groups.append({'model_key': model, 'requested_model': scope['models'][model], 'genre': genre,
                           **make_group(by_group[(model, genre)], results, scope['planned_by_genre'][genre])})
    subforms = defaultdict(list)
    for r in rows:
        subforms[(r['model_key'], r['genre'], r['subform'])].append(r)
    subform_groups = [{'model_key': m, 'genre': g, 'subform': s, **make_group(rr, results, len(rr))}
                      for (m, g, s), rr in sorted(subforms.items())]
    counts = Counter(r['status'] for r in results.values())
    summary = {'updated_at': rw.now(), 'planned': scope['planned'], 'returned': len(rows),
               'reviewed': counts.get('reviewed', 0), 'review_errors': counts.get('error', 0),
               'awaiting_generation': scope['planned']-len(rows), 'awaiting_review': len(rows)-len(results),
               'status': 'complete' if counts.get('reviewed', 0) == scope['planned'] else 'in_progress',
               'disposition': 'annotations_only_no_rejection_or_regeneration', 'reviewer': rw.MODEL,
               'length_definition': 'Whitespace-delimited words in unchanged full outputs, including headings. Threshold counts are not extracted views.',
               'genre_definition': 'Requested genre/subform from frozen briefs. Jev assesses delivery of the requested form; this is not an independent relabelling of genre.',
               'groups': groups, 'subforms': subform_groups,
               'form_choices': dict(Counter(r['answers']['form']['choice'] for r in results.values() if r['status'] == 'reviewed')),
               'input_tokens': sum(r.get('usage', {}).get('input_tokens', 0) for r in results.values())}
    save_lines(PUBLIC/'results.jsonl', results.values())
    save(PUBLIC/'summary.json', summary)
    lines = ['# Generated collection: length and form', '',
             f"Updated: {summary['updated_at']}. Jev: `{rw.MODEL}`.", '',
             f"Planned **{summary['planned']}**; returned **{len(rows)}**; Jev-reviewed **{summary['reviewed']}**; awaiting generation **{summary['awaiting_generation']}**; awaiting review **{summary['awaiting_review']}**; review errors **{summary['review_errors']}**.", '',
             'Category/form are the primary diagnostics. Fidelity and exact-brief details remain secondary annotations. No sample is rejected, rewritten or regenerated from these results.', '',
             summary['genre_definition'], '', summary['length_definition'], '',
             'Coverage is incomplete until every planned cell returns; compare model counts alongside lengths. A dash means no returned data.', '',
             '## Median words by model and requested genre', '',
             '| Model | '+ ' | '.join(LABELS)+' |', '| --- | '+' | '.join(['---:']*6)+' |']
    lookup = {(g['model_key'], g['genre']): g for g in groups}
    for model in scope['models']:
        values = [str(lookup[(model, g)]['words']['median']) if lookup[(model, g)]['words'] else '—' for g in GENRES]
        lines.append('| '+model+' | '+' | '.join(values)+' |')
    lines += ['', '## Requested form delivered: Yes / reviewed', '',
              'These are Jev choices, not verified accuracy. Partial, No and Uncertain remain separate below; confidence is retained per work.', '',
              '| Model | '+' | '.join(LABELS)+' |', '| --- | '+' | '.join(['---:']*6)+' |']
    for model in scope['models']:
        lines.append('| '+model+' | '+' | '.join(f"{lookup[(model, g)]['form'].get('yes', 0)}/{lookup[(model, g)]['reviewed']}" if lookup[(model, g)]['reviewed'] else '—' for g in GENRES)+' |')
    lines += ['', '## Full model/genre breakdown', '',
              '| Model | Genre | Planned | Returned | Reviewed | Median words | P10–P90 | ≥200 / ≥500 / ≥1,000 | Form Yes | Partial | No | Uncertain | Errors |',
              '| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for g in groups:
        w = g['words']; f = g['form']; a = g['at_least_words']
        lines.append(f"| {g['model_key']} | {g['genre']} | {g['planned']} | {g['returned']} | {g['reviewed']} | {w['median'] if w else '—'} | {str(w['p10'])+'–'+str(w['p90']) if w else '—'} | {a['200']} / {a['500']} / {a['1000']} | {f.get('yes',0)} | {f.get('partial',0)} | {f.get('no',0)} | {f.get('uncertain',0)} | {g['review_errors']} |")
    lines += ['', '## Inspection and provenance', '',
              '- `summary.json` also breaks down requested subforms and task/completeness decisions.',
              '- `results.jsonl` preserves every Jev decision, confidence, probability distribution, usage and input/output hashes.',
              '- `spot-check-queue.json` selects at most six works, one per genre, from non-Yes/low-confidence form decisions. Fidelity does not affect selection.',
              '- Exact full-text requests, raw replies and the short spot-check reading packet stay in ignored `local-data/review/returned-works-v1/`.',
              '- The original 108-work pilot and its fidelity annotations remain preserved. No general-purpose model reviews the full collection.', '']
    notes_path = PRIVATE/'spot-check-notes.jsonl'
    if notes_path.exists():
        notes = [json.loads(line) for line in notes_path.read_text(encoding='utf-8').splitlines()]
        lines += [f"Targeted assistant spot checks completed: {len(notes)}/6 maximum. These are form/category diagnostics only; no sample exclusions.", '']
    (PUBLIC/'REPORT.md').write_text('\n'.join(lines), encoding='utf-8')
    progress = {k: summary[k] for k in ('updated_at', 'planned', 'returned', 'reviewed', 'awaiting_generation', 'awaiting_review', 'review_errors', 'status')}
    save(PRIVATE/'progress.json', progress)
    return progress


def run(workers=4):
    rows = prepare()
    api_key = rw.key()
    if not api_key:
        raise RuntimeError('TYPESAFE_API_KEY missing; no requests sent')
    # Cached pilot decisions use the identical payload and are not purchased again.
    results = {r['review_id']: value for r in rows if (value := saved_result(r)) is not None}
    pending = [r for r in rows if r['review_id'] not in results and not (rw.PRIVATE/'items'/r['review_id']/'started.json').exists()]
    print(json.dumps({'action': 'review_start', 'available': len(rows), 'new_requests': len(pending)}), flush=True)
    report(rows, results)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(rw.review_one, r, api_key): r for r in pending}
        for n, future in enumerate(as_completed(futures), 1):
            result = future.result()
            results[result['review_id']] = result
            if n % 250 == 0:
                print(json.dumps({'updated_at': rw.now(), 'returned': len(rows),
                                  'reviewed': sum(r['status'] == 'reviewed' for r in results.values()),
                                  'review_errors': sum(r['status'] == 'error' for r in results.values())}), flush=True)
            if n % 1000 == 0:
                report(rows, results)
    progress = report(rows, results)
    spot_queue(rows, results)
    return progress


def select_spots(rows, results, excluded=()):
    chosen = []
    for genre in GENRES:
        candidates = [r for r in rows if r['genre'] == genre and r['review_id'] not in excluded
                      and results.get(r['review_id'], {}).get('status') == 'reviewed']
        if candidates:
            def priority(row):
                a = results[row['review_id']]['answers']['form']
                return (a['choice'] == 'yes', a['confidence'], row['review_id'])
            row = min(candidates, key=priority)
            answer = results[row['review_id']]['answers']['form']
            chosen.append({**row, 'form_choice': answer['choice'], 'form_confidence': answer['confidence'],
                           'selection_reason': 'Non-Yes form first, then lowest form confidence within genre; no fidelity criterion'})
    return chosen


def spot_queue(rows=None, results=None):
    rows = load_rows() if rows is None else rows
    if results is None:
        results = {r['review_id']: v for r in rows if (v := saved_result(r)) is not None}
    old = rw.PRIVATE/'assistant-spot-review.jsonl'
    excluded = {json.loads(line)['review_id'] for line in old.read_text(encoding='utf-8').splitlines()} if old.exists() else set()
    chosen = select_spots(rows, results, excluded)
    notes_path = PRIVATE/'spot-check-notes.jsonl'
    notes = [json.loads(line) for line in notes_path.read_text(encoding='utf-8').splitlines()] if notes_path.exists() else []
    done_genres = {r['genre'] for r in notes}
    if len(notes) > 6 or len(done_genres) != len(notes):
        raise ValueError('Spot-review record exceeds one per genre / six-work budget')
    chosen = [r for r in chosen if r['genre'] not in done_genres]
    save(PUBLIC/'spot-check-queue.json', {'max_works': 6, 'completed': len(notes),
                                       'completed_ids': [r['review_id'] for r in notes],
                                       'policy': POLICY['spot_check_selection'], 'items': chosen})
    # This is the only packet intended for assistant inspection: bounded at six works.
    packet = ['# Targeted form spot-check packet (at most six works)', '', 'Full collection decisions are made by Jev; this packet is selected from its form judgments, not fidelity judgments.', '']
    for row in chosen:
        body = rw.read_json(rw.PRIVATE/'items'/row['review_id']/'request.json')
        packet += [f"## {row['review_id']} ({row['genre']}; Jev form {row['form_choice']}, confidence {row['form_confidence']})", '',
                   '### Brief', '', body['state']['writing_brief'], '', '### Returned work', '', body['state']['returned_work'], '']
    (PRIVATE/'spot-check-packet.md').write_text('\n'.join(packet), encoding='utf-8')
    return len(chosen)


@contextmanager
def supervisor_lock():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with (PRIVATE/'supervisor.lock').open('a+b') as stream:
        if stream.tell() == 0:
            stream.write(b'1')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError('A collection review supervisor is already running') from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def supervise(workers=4, max_seconds=86400):
    with supervisor_lock():
        return follow_collection(workers, max_seconds)


def follow_collection(workers=4, max_seconds=86400):
    """Follow accepted generation jobs and review each newly returned work once."""
    from prose_detector.generation import api_batches as batches
    deadline = time.monotonic()+max_seconds
    while time.monotonic() < deadline:
        try:
            batches.run('poll', 'pilot-12')
        except (OSError, RuntimeError) as error:
            save(PRIVATE/'supervisor-status.json', {'state': 'retrying_generation_poll', 'checked_at': rw.now(), 'error_type': type(error).__name__})
            time.sleep(30)
            continue
        config = rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json')
        ids = set(config['preview_assignment_order'])
        ready = []
        for path in batches.ROOT.glob('pilot-12/*/job.json'):
            pilot = rw.read_json(path)
            remainder = rw.read_json(batches.ROOT/'remainder-788'/path.parent.name/'job.json')
            if pilot['state'] == 'collected' and pilot.get('outcomes') == {'response_with_text': 12} and remainder['state'] == 'prepared':
                ready.append(path.parent.name)
        if ready:
            remaining = [r['assignment_id'] for r in load_bank() if r['assignment_id'] not in ids]
            batches.run('submit', 'remainder-788', remaining, ready)
        try:
            batches.run('poll', 'remainder-788')
        except (OSError, RuntimeError) as error:
            save(PRIVATE/'supervisor-status.json', {'state': 'retrying_generation_poll', 'checked_at': rw.now(), 'error_type': type(error).__name__})
            time.sleep(30)
            continue
        try:
            progress = run(workers)
        except OSError as error:
            save(PRIVATE/'supervisor-status.json', {'state': 'retrying_report_write', 'checked_at': rw.now(), 'error_type': type(error).__name__, 'reason': 'Saved per-work receipts remain authoritative; no completed review is repeated'})
            time.sleep(30)
            continue
        print(json.dumps(progress), flush=True)
        if progress['status'] == 'complete':
            save(PRIVATE/'supervisor-status.json', {'state': 'complete', **progress})
            return progress
        if progress['awaiting_generation'] == 0:
            save(PRIVATE/'supervisor-status.json', {'state': 'needs_attention', **progress})
            return progress
        jobs = [rw.read_json(path) for path in batches.ROOT.glob('*/*/job.json')]
        if any(j['state'] in {'submission_uncertain', 'batch_failed', 'batch_expired', 'batch_cancelled'} for j in jobs):
            save(PRIVATE/'supervisor-status.json', {'state': 'needs_attention', 'reason': 'Provider job terminal or submission ambiguous; no automatic resubmission', **progress})
            return progress
        save(PRIVATE/'supervisor-status.json', {'state': 'waiting_for_generation', **progress})
        time.sleep(30)
    save(PRIVATE/'supervisor-status.json', {'state': 'time_limit_reached', 'checked_at': rw.now()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['run', 'report', 'supervise', 'spot-queue'])
    parser.add_argument('--workers', type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    if args.action == 'run': result = run(args.workers)
    elif args.action == 'supervise': result = supervise(args.workers)
    elif args.action == 'spot-queue': result = spot_queue()
    else: result = report()
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
