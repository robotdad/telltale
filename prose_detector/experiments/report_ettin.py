"""Compare the selected Ettin development checkpoints with the normalized CPU controls."""
import json
from pathlib import Path
from prose_detector.common.paths import REPO_ROOT


def main():
    root = REPO_ROOT/'data/experiments/encoder-ettin-layout-v2'
    cpu = json.loads((root.parent/'cpu-controls-v1/metrics.json').read_text())['results']
    names = {'fiction':'Fiction','essays_reviews_memoir_personal_narrative':'Essays / reviews / memoir',
             'journalism_reportage':'Journalism','expository':'Expository','poetry':'Whole poems',
             'correspondence':'Whole letters'}
    selected = {}
    for n in (200,500,1000):
        epochs = [r for r in json.loads((root/'metrics.json').read_text()) if r['length']==n]
        best = max(epochs,key=lambda r:(r['macro_ba'],-r['false_positives'],-r['epoch']))
        if best!=json.loads((root/f'best-{n}.json').read_text()):
            raise ValueError('Checkpoint selection differs from protocol')
        selected[n] = best
    out = ['# Ettin encoder development results','',
           'Full encoder and binary head fine-tuning on DGX Spark. Each epoch used all 500 human and 4,909 generated training units with the pinned class, genre and generator weights. Selected each length checkpoint using development macro-genre balanced accuracy, then human false positives, then earliest epoch. All reported decisions use score 0.5.','',
           '| Length | Selected epoch | Ettin macro BA | CPU word + character | CPU character | Ettin human false positives / 100 |',
           '| ---: | ---: | ---: | ---: | ---: | ---: |']
    for n,r in selected.items():
        controls = {r['control']:r for r in cpu if r['length']==n and r['transform']=='layout_normalized'}
        out.append(f"| {n} | {r['epoch']} | {100*r['macro_ba']:.1f}% | {100*controls['word_character']['macro_genre_ba']:.1f}% | {100*controls['character']['macro_genre_ba']:.1f}% | {r['false_positives']} |")
    out += ['', '## Genre and length','',
            'Cells give Ettin balanced accuracy, followed by normalized CPU word + character balanced accuracy. Whole poems and letters enter every arm at their natural length.', '',
            '| Genre | Humans / generated | 200 | 500 | 1,000 |','| --- | ---: | ---: | ---: | ---: |']
    for genre,name in names.items():
        cells = []
        for n,r in selected.items():
            e = r['by_genre'][genre]
            c = next(c for c in cpu if c['length']==n and c['control']=='word_character' and c['transform']=='layout_normalized')['slices']['genre'][genre]
            cells.append(f"{100*e['balanced_accuracy']:.1f}% / {100*c['balanced_accuracy']:.1f}%")
        out.append(f"| {name} | {e['humans']} / {e['generated']} | "+' | '.join(cells)+' |')
    out += ['', '## Scope and evidence','',
            'Development contains 100 human and 787 generated units. Selection and scoring use the same development population. This comparison describes development performance after checkpoint selection. The [locked protocol](../../../docs/DETECTOR-PROTOCOL.md) governs later calibration and tests. The encoder input policy matches the CPU layout-normalized condition on every development view. Five training or reserved views differ because the encoder removes standalone heading markers independently of position.','',
            'The [run configuration](run-config.json) pins the checkpoint revision, input and trainer hashes, optimizer, precision and batch sizes. The epoch ledger is [metrics.json](metrics.json). Retained predictions reference every development sample ID. Model weights and private text stay on the training host or in ignored local storage.']
    (root/'REPORT.md').write_text('\n'.join(out)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
