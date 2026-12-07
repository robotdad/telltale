"""Prepare uniform prose-only length views without changing raw generations."""
from prose_detector.common.paths import CONFIG_DIR
import hashlib
import json
from pathlib import Path
from prose_detector.corpus.prepare_essay_length_candidates import approximate_variants
from prose_detector.common.prose_view import prose_view
from prose_detector.common.storage import ROOT


def main():
    folder = ROOT/'experiments/length-v1'
    generated = folder/'generation-v1'
    sources = []
    metadata = {}
    adjudications=json.loads((CONFIG_DIR / 'generation_adjudications.json').read_text(encoding='utf-8'))
    excluded=[]
    for line in (folder/'human-length-views-v3.jsonl').read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        meta={key:row[key] for key in ('bundle_id','document_id','genre','split','leakage_groups')}
        meta['source_id']='long-'+hashlib.sha256(row['bundle_id'].encode()).hexdigest()[:16]
        metadata[row['bundle_id']]=meta
        sources.append(('human',row['bundle_id'],row['variants'][-1]['text'],meta))
    incomplete = []
    for family in ('sol','terra','luna','opus','sonnet','haiku'):
        paths = (generated/'openai'/family).glob('long-*.json') if family in ('sol','terra','luna') else (generated/'claude'/family).glob('*/sample.json')
        for path in sorted(paths):
            try:
                row = json.loads(path.read_text(encoding='utf-8-sig'))
                decision=adjudications.get(f"{family}:{row['id']}",{})
                if decision.get('include_in_comparison') is False:
                    excluded.append({'family':family,'id':row['id'],'reason':decision['reason']})
                    continue
                meta=metadata[row['bundle_id']]
                assert row['id']==meta['source_id'] and row['split']==meta['split'] and row['genre']==meta['genre']
                sources.append((family,row['id'],row['text'],meta))
            except (ValueError,KeyError):
                incomplete.append(str(path))
    rows = []
    removed_counts = {}
    for family, source_id, raw, meta in sources:
        text, removed = prose_view(raw)
        removed_counts[family] = removed_counts.get(family,0) + bool(removed)
        rows.append({**meta,'id':source_id,'family':family,'label':'human' if family=='human' else 'generated',
            'raw_text_sha256':hashlib.sha256(raw.encode()).hexdigest(),
            'prose_text_sha256':hashlib.sha256(text.encode()).hexdigest(),'prose_text':text,
            'removed_headings':removed,'variants':approximate_variants(text),
            'policy':'explicit Markdown heading lines removed for every class; nearest sentence end; original outputs retained',
            'training_ready':False})
    out = generated/'comparison-views.jsonl'
    temp = out.with_suffix('.tmp')
    temp.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    temp.replace(out)
    report = {'records':len(rows),'records_with_headings_removed':removed_counts,
        'review_exclusions':excluded,
        'incomplete_files_skipped':incomplete,'no_long_view':sum(r['variants'] is None for r in rows),
        'training_ready':False}
    (generated/'comparison-views-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
