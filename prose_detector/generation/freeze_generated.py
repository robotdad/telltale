"""Select generated roots from saved provider receipts and freeze only a complete cohort."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile
import time

from prose_detector.common.paths import LOCAL_DATA, REPO_ROOT
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants
from prose_detector.corpus.select_fixed_collection import row_text, shingles
from prose_detector.generation import api_batches as api, close_collection as close, supplement
from prose_detector.review import generated_collection as gc, returned_works as rw
from prose_detector.review.extraction_capacity import QUOTAS, windows

DEST = REPO_ROOT/'data/collections/generated-representative-v2'
PLAN = REPO_ROOT/'data/generation-plan/representative-v2'


class DuplicateIndex:
    """Exact root hash or >=80% containment of the shorter set of eight-word shingles."""
    def __init__(self):
        self.hashes = {}
        self.postings = {}
        self.sizes = []
        self.ids = []

    def admit(self, ident, text):
        digest = rw.digest(text)
        if digest in self.hashes:
            return self.hashes[digest]
        grams = shingles(text)
        hits = Counter()
        for gram in grams:
            refs = self.postings.get(gram)
            if isinstance(refs, int):
                hits[refs] += 1
            elif refs:
                hits.update(refs)
        for i, count in hits.items():
            if 5*count >= 4*min(len(grams), self.sizes[i]):
                return self.ids[i]
        i = len(self.ids)
        self.ids.append(ident)
        self.hashes[digest] = ident
        self.sizes.append(len(grams))
        for gram in grams:
            refs = self.postings.get(gram)
            if refs is None:
                self.postings[gram] = i
            elif isinstance(refs, int):
                self.postings[gram] = [refs, i]
            else:
                refs.append(i)
        return None


def candidates():
    models = rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json')['models']
    primary = [k for k in models if supplement.role(k) == 'primary_candidate']
    banks = [rw.load_bank(require_complete=True), supplement.verified_bank()]
    for doc in rw.read_json(PLAN/'brief-bank-freeze.json')['documents']:
        if api.sha((REPO_ROOT/doc['path']).read_bytes()) != doc['sha256']:
            raise ValueError('Baseline brief file changed')
    seen, groups = set(), {}
    pool, baseline, outstanding = defaultdict(list), Counter(), []
    for root, bank, condition in ((api.ROOT,banks[0],'baseline'),(supplement.ROOT,banks[1],'supplement-01'),
                                  (close.ROOT,banks[1],'closeout')):
        by_id = {b['assignment_id']:b for b in bank}
        for path in sorted(root.glob('*/*/job.json')):
            model = path.parent.name
            if model not in primary:
                continue
            job = rw.read_json(path)
            if job['state'] != 'collected':
                outstanding.append(str(path.relative_to(REPO_ROOT)))
                continue
            requests = {r['custom_id']:r for r in close.lines(path.parent/'requests.jsonl')}
            outputs = close.lines(path.parent/'outputs.jsonl')
            raw_items = close.lines(path.parent/'results.raw.jsonl')
            raw = {item['custom_id']:item for item in raw_items}
            if (len(outputs) != job['count'] or len(outputs) != len(requests) or len(raw_items) != len(raw)
                    or raw.keys() != requests.keys() or set(requests) != {r['custom_id'] for r in outputs}):
                raise ValueError('Incomplete or repeated receipt IDs in '+str(path))
            for r in outputs:
                req = requests[r['custom_id']]
                normalized = api.extract_result(job['provider'], raw[r['custom_id']])
                if any(r[k] != v for k,v in normalized.items()):
                    raise ValueError('Normalized result differs from raw provider response '+r['custom_id'])
                brief = by_id[req['assignment_id']]
                aid, genre, split = (brief[k] for k in ('assignment_id','genre','split'))
                for k in ('assignment_id','genre','split','prompt_sha256'):
                    if req[k] != brief[k] or r[k] != brief[k]:
                        raise ValueError('Brief/receipt mismatch '+aid)
                key = model, aid
                term = brief['topic_group']
                if key in seen or groups.setdefault(term,split) != split:
                    raise ValueError('Duplicate assignment or split leakage '+aid)
                seen.add(key)
                if condition == 'baseline':
                    baseline[model] += 1
                body = req['exact_request_body']
                if (body != api.request_body(models[model],brief['prompt'],job['max_output_tokens'])
                        or req['requested_model'] != models[model] or r['requested_model'] != models[model]
                        or rw.digest(r['text']) != r['text_sha256']):
                    raise ValueError('Request/response provenance mismatch '+aid)
                if not r['text'].strip() or r['outcome'] not in ('response_with_text','truncated'):
                    continue
                text = r['text']
                natural = genre in ('poetry','correspondence')
                spans = [] if natural else windows(text,1000)
                if natural:
                    spans = [dict(character_offsets=[0,len(text)],word_offsets=[0,len(text.split())],
                                  actual_words=len(text.split()),sha256=r['text_sha256'])]
                for i,span in enumerate(spans):
                    start,end = span['character_offsets']
                    excerpt = text[start:end]
                    if rw.digest(excerpt) != span['sha256']:
                        raise ValueError('Excerpt hash mismatch')
                    rank = (i, condition != 'baseline', rw.digest('generated-representative-v2/'+model+'/'+aid))
                    unit = dict(unit_id=model+'/'+aid+'/'+str(i+1),model_key=model,requested_model=models[model],
                                reported_model=r.get('reported_model'),assignment_id=aid,topic_group=term,split=split,
                                genre=genre,subform=brief['subform'],condition=condition,review_id=rw.identity(model,aid),
                                prompt_sha256=brief['prompt_sha256'],source_document=brief['source_document'],
                                source_document_sha256=brief['source_document_sha256'],custom_id=r['custom_id'],
                                private_receipt_dir=path.parent.relative_to(LOCAL_DATA).as_posix(),
                                request_body_sha256=rw.digest(json.dumps(body,sort_keys=True,ensure_ascii=False)),
                                parent_sha256=r['text_sha256'],outcome=r['outcome'],stop_reason=r['stop_reason'],
                                natural_unit=natural,**span)
                    pool[model,genre].append((rank,unit,excerpt))
    return primary,pool,baseline,outstanding


def verify(folder):
    """Reconstruct every indexed root and nested view from the retained raw response."""
    manifest = rw.read_json(folder/'freeze.json')
    index = folder/'generated-index.jsonl'
    if api.sha(index.read_bytes()) != manifest['index_sha256']:
        raise ValueError('Frozen index changed')
    rows = close.lines(index)
    by_folder = defaultdict(list)
    counts = Counter()
    splits = {}
    for row in rows:
        by_folder[row['private_receipt_dir']].append(row)
        counts[row['model_key'],row['genre']] += 1
        group = row['topic_group']
        if splits.setdefault(group,row['split']) != row['split']:
            raise ValueError('Frozen group crosses splits')
    models = rw.read_json(REPO_ROOT/'configs/generation_fixed_humans.json')['models']
    expected = {(m,g):q for m in models if supplement.role(m)=='primary_candidate' for g,q in QUOTAS.items()}
    if counts != expected or len({r['unit_id'] for r in rows}) != 9000:
        raise ValueError('Frozen cohort counts differ')
    human = REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json'
    if api.sha(human.read_bytes()) != manifest['human_freeze_sha256']:
        raise ValueError('Frozen human reference changed')
    for rel,subset in by_folder.items():
        source = LOCAL_DATA/rel
        job = rw.read_json(source/'job.json')
        requests = {r['custom_id']:r for r in close.lines(source/'requests.jsonl')}
        raw = {r['custom_id']:r for r in close.lines(source/'results.raw.jsonl')}
        for row in subset:
            cid = row['custom_id']
            request = requests[cid]
            body = request['exact_request_body']
            text = api.extract_result(job['provider'],raw[cid])['text']
            a,b = row['character_offsets']
            passage = text[a:b]
            if (row['parent_sha256'] != rw.digest(text) or row['sha256'] != rw.digest(passage)
                    or row['actual_words'] != len(passage.split())
                    or row['request_body_sha256'] != rw.digest(json.dumps(body,sort_keys=True,ensure_ascii=False))
                    or any(row[k] != request[k] for k in ('prompt_sha256','requested_model','assignment_id','genre','split'))):
                raise ValueError('Frozen receipt mismatch '+row['unit_id'])
            for v in row['views']:
                x,y = v['segment_text_offsets']
                view = passage[x:y]
                if rw.digest(view)!=v['sha256'] or len(view.split())!=v['actual_words']:
                    raise ValueError('Frozen view mismatch '+row['unit_id'])
    return manifest


def freeze(write=False):
    if (DEST/'freeze.json').exists():
        return verify(DEST)
    primary,pool,baseline,outstanding = candidates()
    humans = LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl'
    human_manifest = REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json'
    if api.sha(humans.read_bytes()) != rw.read_json(human_manifest)['private_humans_sha256']:
        raise ValueError('Human freeze integrity failure')
    index = DuplicateIndex()
    for r in close.lines(humans):
        index.admit(r['excerpt_id'],row_text(r))
    rows,duplicates,cells = [],[],[]
    for model in primary:
        for genre,quota in QUOTAS.items():
            selected = []
            for _,unit,text in sorted(pool[model,genre],key=lambda item:item[0]):
                match = index.admit(unit['unit_id'],text)
                if match:
                    duplicates.append([unit['unit_id'],match])
                    continue
                variants = [] if unit['natural_unit'] else approximate_variants(text)
                if not unit['natural_unit'] and (not variants or [v['target_words'] for v in variants] != [200,500,1000]):
                    raise ValueError('Missing nested views '+unit['unit_id'])
                unit['views'] = []
                previous = ''
                for v in variants:
                    a,b = v['segment_text_offsets']
                    if text[a:b] != v['text'] or rw.digest(text[a:b]) != v['sha256'] or not v['text'].startswith(previous):
                        raise ValueError('View reconstruction failed')
                    previous = v['text']
                    unit['views'].append({k:value for k,value in v.items() if k!='text'})
                selected.append(unit)
                if len(selected) == quota:
                    break
            cells.append(dict(model=model,genre=genre,target=quota,available=len(pool[model,genre]),
                              selected=len(selected),missing=quota-len(selected),
                              split_counts=dict(Counter(r['split'] for r in selected))))
            rows.extend(selected)
    ready = not outstanding and len(primary)==9 and all(baseline[m]==800 for m in primary) and len(rows)==9000
    report = dict(checked_at=api.now(),ready=ready,selected_candidates=len(rows),baseline_returns=baseline,
                  pending_jobs=outstanding,cells=cells,duplicate_exclusions=duplicates)
    gc.save(close.PUBLIC/'selection-audit.json',report)
    lines = ['# Generated selection closeout', '', f"Audited {report['checked_at']}. Eligible selected units {len(rows):,} / 9,000.",
             '', '| Generator | Fiction | Essays | Journalism | Expository | Poems | Letters | Missing |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for model in primary:
        group = [c for c in cells if c['model']==model]
        values = [c['selected'] for c in group] + [sum(c['missing'] for c in group)]
        lines.append('| '+model+' | '+' | '.join(map(str,values))+' |')
    lines += ['', 'The [selection audit](selection-audit.json) records split counts, pending shards and duplicate exclusions.',
              'Only a published local freeze manifest marks the cohort frozen.']
    (close.PUBLIC/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    if not (ready and write):
        return report
    with tempfile.TemporaryDirectory(dir=DEST.parent) as folder:
        stage = Path(folder)/DEST.name
        gc.save_lines(stage/'generated-index.jsonl',rows)
        manifest = dict(collection_id=DEST.name,status='frozen',frozen_at=api.now(),units=len(rows),
                        index_sha256=api.sha((stage/'generated-index.jsonl').read_bytes()),
                        human_freeze_sha256=api.sha(human_manifest.read_bytes()),
                        selection_implementation_sha256=api.sha(Path(__file__).read_bytes()),
                        selection_order='first root per parent, baseline first within root number, then seeded SHA-256 order',
                        training_started=False,**report)
        gc.save(stage/'freeze.json',manifest)
        verify(stage)
        stage.rename(DEST)
    return manifest


def follow():
    """Wait locally for the authorized reserve, then freeze or report the exact residual."""
    while True:
        luna_done = all(rw.read_json(api.ROOT/shard/'luna/job.json')['state']=='collected'
                        for shard in ('pilot-12','remainder-788'))
        filled = all((close.PUBLIC/(model+'.json')).exists()
                     and rw.read_json(close.PUBLIC/(model+'.json'))['roots'] >= target
                     for model,(_,target) in close.CELLS.items())
        reserve_files = [close.PUBLIC/('luna-'+g+'.json') for g in QUOTAS
                         if g not in ('poetry','correspondence')]
        reserve = [rw.read_json(path) for path in reserve_files if path.is_file()]
        ended = len(reserve)==len(reserve_files) and all(
            cell['missing']==0 or cell['requests']>=cell['request_cap'] for cell in reserve)
        if luna_done and filled and ended:
            return freeze(write=True)
        time.sleep(30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true')
    parser.add_argument('--follow',action='store_true')
    args = parser.parse_args()
    result = follow() if args.follow else freeze(args.freeze)
    print(json.dumps({k:result.get(k) for k in ('status','ready','selected_candidates','pending_jobs')}))
