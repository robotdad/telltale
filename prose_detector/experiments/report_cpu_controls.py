"""Render tables from the immutable CPU development run and check its score ledger."""
from collections import Counter
import json
from statistics import median

from prose_detector.common.paths import REPO_ROOT


def replay(folder, dev, config):
    """Reload each saved CPU model and compare development probabilities by unit ID."""
    import joblib
    import numpy as np
    from scipy.sparse import hstack
    from threadpoolctl import threadpool_limits
    from prose_detector.experiments.cpu_controls import PRIVATE, digest, normalize, numeric
    by_fit = {}
    with (folder/'development-predictions.jsonl').open() as src:
        for line in src:
            r = json.loads(line)
            by_fit.setdefault((r['length'],r['transform'],r['control']),{})[r['unit']] = r['score']
    verified, bundles = 0, {}
    with threadpool_limits(limits=1):
        for n in config['lengths']:
            for condition in config['conditions']:
                path = PRIVATE/f'{n}-{condition}.joblib'
                bundle = joblib.load(path)
                bundles[path.name] = digest(path.read_bytes())
                texts = [r['views'][n] for r in dev]
                if condition=='layout_normalized':
                    texts = [normalize(text) for text in texts]
                numeric_x = bundle['scale'].transform([numeric(text) for text in texts])
                x = {'format':numeric_x,'length':numeric_x[:,:2],
                     'word':bundle['word'].transform(texts),'character':bundle['character'].transform(texts)}
                x['word_character'] = hstack([x['word'],x['character']],format='csr')
                for control,model in bundle['fits'].items():
                    scores = model.predict_proba(x[control])[:,1]
                    expected = [by_fit[n,condition,control][r['unit']] for r in dev]
                    np.testing.assert_allclose(scores,expected,rtol=0,atol=1e-10)
                    verified += len(scores)
    (folder/'verification.json').write_text(json.dumps(
        dict(development_probabilities_replayed=verified,absolute_tolerance=1e-10,
             private_model_bundle_sha256=bundles),indent=2)+'\n',encoding='utf-8')


def render(folder):
    report = json.loads((folder/'metrics.json').read_text())
    fits = {(r['length'],r['transform'],r['control']):r for r in report['results']}
    config = json.loads((REPO_ROOT/'configs/detector-protocol-v1.json').read_text())
    lengths, controls = config['lengths'], config['controls']
    expected = {(n,t,c) for n in lengths for t in config['conditions'] for c in controls}
    if expected != set(fits) or len(fits)!=len(report['results']):
        raise ValueError('Incomplete CPU comparison')
    dev = set()
    with (folder/'usage.jsonl').open() as stream:
        for line in stream:
            row = json.loads(line)
            if row['split']=='development':
                dev.add(row['unit'])
    scored = {key:set() for key in fits}
    observed = {key:Counter() for key in fits}
    with (folder/'development-predictions.jsonl').open() as stream:
        for line in stream:
            r = json.loads(line)
            key = r['length'],r['transform'],r['control']
            if r['unit'] in scored[key] or r['split']!='development' or r['run']!=report['run']:
                raise ValueError('Prediction identity mismatch')
            if r['predicted']!=int(r['score']>=config['development_threshold']):
                raise ValueError('Decision threshold mismatch')
            scored[key].add(r['unit'])
            observed[key][r['label'],r['predicted']] += 1
    for key,ids in scored.items():
        m = fits[key]['pooled']
        if ids != dev or (observed[key][0,1],observed[key][1,1]) != (m['false_positives'],m['true_positives']):
            raise ValueError('Incomplete predictions or metric mismatch')

    out = ['# CPU controls on frozen development data', '',
           'Fit population: 500 human and 4,909 generated units. Development: 100 human and 787 generated units. Each of the 30 fits saw every training ID with class-, genre- and generator-balanced loss weights. Each development unit has one prediction per fit. The two text conditions and all three prose lengths reuse the same IDs.', '',
           'Balanced accuracy (BA) gives equal weight to human specificity and generated sensitivity. Macro BA gives each of the six genres equal weight. All decisions below use the prespecified uncalibrated 0.5 threshold. Natural works appear whole in each training arm.', '',
           '## All controls', '', 'Values are six-genre macro BA, in percent.', '',
           '| Control | Original 200 | 500 | 1,000 | Layout-normalized 200 | 500 | 1,000 |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    names = {'length':'Length only','format':'Length and format','word':'Word TF-IDF','character':'Character TF-IDF',
             'word_character':'Word + character TF-IDF'}
    for c in controls:
        vals = [fits[n,t,c]['macro_genre_ba'] for t in config['conditions'] for n in lengths]
        out.append('| '+names[c]+' | '+' | '.join(f'{100*v:.1f}' for v in vals)+' |')
    out += ['', '## Development by genre and length', '',
            'Cells give BA in percent, followed by human false positives and generated true positives. The H/G column gives the denominators. Each table uses its stated input condition for both fitting and scoring.', '']
    genres = {'fiction':'Fiction','essays_reviews_memoir_personal_narrative':'Essays / reviews / memoir',
              'journalism_reportage':'Journalism','expository':'Expository','poetry':'Whole poems','correspondence':'Whole letters'}
    for t in config['conditions']:
        for c in controls:
            out += ['### '+names[c]+' Â· '+t.replace('_',' '),'',
                    '| Genre | H / G | 200 | 500 | 1,000 |','| --- | ---: | ---: | ---: | ---: |']
            for g,label in genres.items():
                vals = [fits[n,t,c]['slices']['genre'][g] for n in lengths]
                m = vals[0]
                cells = [f"{100*v['balanced_accuracy']:.1f} ({v['false_positives']}, {v['true_positives']})" for v in vals]
                out.append(f"| {label} | {m['humans']} / {m['generated']} | "+' | '.join(cells)+' |')
            out.append('')
    out += ['## Pooled uncertainty', '', 'Combined word + character control. Percentile intervals resample all development rows from each drawn human leakage component or generated topic group together.', '',
            '| Input | Length | Pooled BA | Grouped 95% interval | Human false positives / 100 | Generated detections / 787 |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
    for t in config['conditions']:
        for n in lengths:
            r = fits[n,t,'word_character']
            m = r['pooled']
            low,high = r['pooled_interval']
            out.append(f"| {t.replace('_',' ')} | {n} | {100*m['balanced_accuracy']:.1f}% | {100*low:.1f}–{100*high:.1f}% | {m['false_positives']} | {m['true_positives']} |")
    out += ['', '## Source and generator diagnostics', '',
            'Original-text combined control. For human sources, cells give false positives / human units. For generators and generation conditions, cells give true positives / generated units.', '',
            '| Source, generator or condition | 200 | 500 | 1,000 |','| --- | ---: | ---: | ---: |']
    for field in ('source','condition'):
        for k in sorted(fits[200,'original','word_character']['slices'][field]):
            if field=='condition' and k=='human':
                continue
            cells = []
            for n in lengths:
                m = fits[n,'original','word_character']['slices'][field][k]
                cells.append(f"{m['false_positives']}/{m['humans']}" if m['humans'] else f"{m['true_positives']}/{m['generated']}")
            out.append('| '+k+' | '+' | '.join(cells)+' |')
    from prose_detector.experiments.cpu_controls import load, heading
    _, dev_rows = load(config)
    replay(folder,dev_rows,config)
    layout = []
    for n in lengths:
        for g in [*genres,'all prose']:
            for label in (0,1):
                texts = [r['views'][n] for r in dev_rows if r['label']==label and
                         (r['genre']==g or (g=='all prose' and r['genre'] not in ('poetry','correspondence')))]
                layout.append(dict(length=n,genre=g,label=label,count=len(texts),
                                   multiline=sum(len(s.splitlines())>1 for s in texts),
                                   markdown_heading=sum(bool(heading.search(s)) for s in texts),
                                   median_words=median(len(s.split()) for s in texts)))
    (folder/'layout-diagnostics.json').write_text(json.dumps(layout,indent=2)+'\n',encoding='utf-8')
    out += ['', '## Measured layout difference', '',
            'Development prose views spanning more than one line in the original input. The [underlying counts](layout-diagnostics.json) include each genre and natural form separately.', '',
            '| Prose length | Human multiline | Generated multiline |','| ---: | ---: | ---: |']
    for n in lengths:
        cell = [r for r in layout if r['genre']=='all prose' and r['length']==n]
        out.append('| '+str(n)+' | '+' | '.join(f"{r['multiline']}/{r['count']}" for r in cell)+' |')
    def macro(control,transform,n=500):
        return 100*fits[n,transform,control]['macro_genre_ba']
    h,g = [r for r in layout if r['genre']=='all prose' and r['length']==500]
    overview = [
        f"At 500 words, {h['multiline']}/{h['count']} human prose views and {g['multiline']}/{g['count']} generated prose views contain a line break. Raw layout alone exposes a collection difference that an encoder can learn.",
        f"At 500 words, length alone scored {macro('length','original'):.1f}% macro BA. Adding format raised it to {macro('format','original'):.1f}%. After layout normalization, the same format control scored {macro('format','layout_normalized'):.1f}%.",
        f"The combined word and character classifier scored {macro('word_character','original'):.1f}% on original inputs and {macro('word_character','layout_normalized'):.1f}% after normalization at 500 words. The ablation measures sensitivity to the specified layout edits. Source vocabulary, topic, publication period and other collection differences can still contribute.",
        'The internal and challenge partitions remain available for the locked encoder comparison. Development has 10–25 human units in each genre, so a single false positive materially changes a genre estimate.'
    ]
    out[2:2] = [p for sentence in overview for p in (sentence,'')]
    out += ['', '## Reproduction', '', 'Run `python -m prose_detector experiments cpu-controls` in the study CPU environment with both private collections present and a fresh output directory. Stored model bundles stay under ignored `local-data/experiments/cpu-controls-v1/`. The [protocol](../../../docs/DETECTOR-PROTOCOL.md), [metrics and environment](metrics.json), [actual sample use and weights](usage.jsonl) and [development predictions](development-predictions.jsonl) are tracked. Calibration, internal-test and challenge predictions remain sealed.', '']
    out += ['Rebuild this report and replay every saved probability with `python -m prose_detector.experiments.report_cpu_controls`. The [replay receipt](verification.json) records model-bundle hashes and the number of scores verified.', '']
    (folder/'REPORT.md').write_text('\n'.join(out),encoding='utf-8')


if __name__=='__main__':
    render(REPO_ROOT/'data/experiments/cpu-controls-v1')
