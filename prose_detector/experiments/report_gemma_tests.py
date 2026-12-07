"""Verify and report Gemma's identical locked tests at the retained 0.5 cutoff."""
from collections import defaultdict
import json
import math
from prose_detector.common.paths import LOCAL_DATA,REPO_ROOT
from prose_detector.generation.mixed_text import read_lines
from prose_detector.generation.api_batches import sha,now
from prose_detector.review.generated_collection import save,save_lines


def metrics(rows):
    humans=[r for r in rows if r['label']==0];ai=[r for r in rows if r['label']==1]
    fp=sum(r['score']>=.5 for r in humans);tp=sum(r['score']>=.5 for r in ai)
    return dict(humans=len(humans),false_positives=fp,human_fpr=fp/len(humans) if humans else None,
                generated=len(ai),true_positives=tp,recall=tp/len(ai) if ai else None)


def main():
    source=LOCAL_DATA/'experiments/gemma-layout-v2/locked-tests'
    target=REPO_ROOT/'data/experiments/gemma-layout-v2/locked-tests'
    ettin=REPO_ROOT/'data/experiments/encoder-ettin-layout-v2/locked-tests'
    config=json.loads((source/'config.json').read_text());progress=json.loads((source/'progress.json').read_text())
    assert progress['state']=='complete'
    assert config['inputs_sha256']==json.loads((ettin/'config.json').read_text())['inputs_sha256']
    results=[];errors=[];hashes={}
    for train in (200,500,1000):
        for test in (200,500,1000):
            name=f'predictions-{train}-{test}.jsonl'
            rows=read_lines(source/name);reference={r['unit']:r for r in read_lines(ettin/name)}
            assert len(rows)==len({r['unit'] for r in rows})==len(reference)==2786
            for row in rows:
                assert all(row[k]==reference[row['unit']][k] for k in ('label','genre','split','group','source','condition'))
                assert math.isfinite(row['score']) and 0<=row['score']<=1
                if (row['score']>=.5)!=bool(row['label']):errors.append(row)
            for split in ('internal_test','challenge'):
                subset=[r for r in rows if (r['split']=='internal_test')==(split=='internal_test')]
                genres={g:metrics([r for r in subset if r['genre']==g]) for g in sorted({r['genre'] for r in subset})}
                conditions={g:metrics([r for r in subset if r['condition']==g]) for g in sorted({r['condition'] for r in subset})}
                results.append(dict(train_length=train,test_length=test,split=split,cutoff=.5,
                                    **metrics(subset),genres=genres,conditions=conditions))
            (target/name).parent.mkdir(parents=True,exist_ok=True)
            (target/name).write_bytes((source/name).read_bytes());hashes[name]=sha((source/name).read_bytes())
    save(target/'metrics.json',dict(operating_point='original_0.5',results=results))
    save_lines(target/'errors.jsonl',errors)
    save(target/'config.json',config)
    save(target/'receipt.json',dict(complete=True,at=now(),cells=9,units_per_cell=2786,
        elapsed_seconds=progress['elapsed_seconds'],inputs_sha256=config['inputs_sha256'],
        all_ids_labels_genres_groups_splits_match_ettin=True,prediction_hashes=hashes,
        backbone_mode='frozen Gemma features plus supervised linear heads; no LoRA',cutoff_refit=False))
    out=['# Gemma locked test results','',
         'Same normalized text and unit IDs as Ettin; retained frozen-feature heads, original 0.5 cutoff. No threshold selection or additional fitting.',
         f'All nine cells completed in {progress["elapsed_seconds"]/60:.1f} minutes. Each contains 300 humans and 2,486 generated units.',
         '', '| Matched length | Split | Human flags | Human flag rate | AI flagged | AI recall |',
         '| ---: | --- | ---: | ---: | ---: | ---: |']
    for row in results:
        if row['train_length']==row['test_length']:
            out.append(f'| {row["train_length"]} | {row["split"]} | {row["false_positives"]}/{row["humans"]} | {row["human_fpr"]:.2%} | {row["true_positives"]}/{row["generated"]} | {row["recall"]:.2%} |')
    out+=['','## Matched-length genre results','',
          '| Length | Split | Genre | Human flags | AI flagged |','| ---: | --- | --- | ---: | ---: |']
    for row in results:
        if row['train_length']!=row['test_length']:continue
        for genre,value in row['genres'].items():
            out.append(f'| {row["train_length"]} | {row["split"]} | {genre} | {value["false_positives"]}/{value["humans"]} | {value["true_positives"]}/{value["generated"]} |')
    out+=['','All nine length combinations and model-condition breakdowns are in metrics.json; errors.jsonl retains error IDs and scores. Zero observed human flags does not establish zero population risk. These passage results do not establish document highlighting performance.','']
    (target/'REPORT.md').write_bytes('\n'.join(out).encode())
    print('\n'.join(out[:14]))


if __name__=='__main__':main()
