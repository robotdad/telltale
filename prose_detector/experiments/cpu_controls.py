"""Fit the locked CPU study. Only train and development texts enter the estimators."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import platform
import re
import sys
import unicodedata
import warnings

import joblib
import numpy as np
import scipy
from scipy.sparse import hstack
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA
from prose_detector.common.storage import check
from prose_detector.corpus.verify_frozen_collection import verify as verify_humans
from prose_detector.generation.freeze_generated import DEST, verify as verify_generated
from prose_detector.generation.close_collection import lines

RUN = 'cpu-controls-v1'
PUBLIC = REPO_ROOT/'data/experiments'/RUN
PRIVATE = LOCAL_DATA/'experiments'/RUN
CONFIG = REPO_ROOT/'configs/detector-protocol-v1.json'
ACTIVE = {'train', 'development'}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True)+'\n', encoding='utf-8')


def dump_rows(path, rows):
    with path.open('w', encoding='utf-8', newline='\n') as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True)+'\n')


def views_for(row, text, human, lengths):
    variants = row['variants' if human else 'views']
    if not variants:
        if row['genre'] not in ('correspondence', 'poetry'):
            raise ValueError('Missing prose views')
        return dict.fromkeys(lengths, text)
    views = {}
    for v in variants:
        a, b = v['segment_text_offsets']
        view = v['text'] if human else text[a:b]
        if digest(view.encode()) != v['sha256'] or len(view.split()) != v['actual_words']:
            raise ValueError('Private view differs from frozen record')
        views[v['target_words']] = view
    if set(views) != set(lengths):
        raise ValueError('Incomplete length arm')
    return views


def load(protocol):
    human_dir = REPO_ROOT/'data/collections/fixed-human-1000-v1'
    for folder, field in [(human_dir, 'human_freeze_sha256'), (DEST, 'generated_freeze_sha256')]:
        if digest((folder/'freeze.json').read_bytes()) != protocol[field]:
            raise ValueError('Protocol freeze mismatch')
    verify_humans(human_dir, reconstruct=False)
    verify_generated(DEST)
    rows = []
    for r in lines(LOCAL_DATA/'excerpts'/human_dir.name/'humans.jsonl'):
        if r['split'] in ACTIVE:
            rows.append(dict(unit=r['excerpt_id'], label=0, genre=r['genre'], split=r['split'],
                             group=r['leakage_group'], source=r['source_id'], condition='human',
                             views=views_for(r, r['text'], True, protocol['lengths'])))
    by_folder = defaultdict(list)
    for r in lines(DEST/'generated-index.jsonl'):
        if r['split'] in ACTIVE:
            by_folder[r['private_receipt_dir']].append(r)
    for folder, subset in by_folder.items():
        parents = {r['custom_id']:r for r in lines(LOCAL_DATA/folder/'outputs.jsonl')}
        for r in subset:
            text = parents[r['custom_id']]['text']
            a,b = r['character_offsets']
            root = text[a:b]
            if digest(text.encode()) != r['parent_sha256'] or digest(root.encode()) != r['sha256']:
                raise ValueError('Parent or root hash mismatch')
            rows.append(dict(unit=r['unit_id'], label=1, genre=r['genre'], split=r['split'],
                             group=r['topic_group'], source=r['model_key'], condition=r['condition'],
                             views=views_for(r, root, False, protocol['lengths'])))
    rows.sort(key=lambda r:r['unit'])
    if len({r['unit'] for r in rows}) != len(rows):
        raise ValueError('Repeated unit ID')
    groups, hashes = {}, {}
    for r in rows:
        key = r['label'], r['group']
        if groups.setdefault(key, r['split']) != r['split']:
            raise ValueError('Group crosses train and development')
        for text in r['views'].values():
            key = digest(' '.join(text.casefold().split()).encode())
            if hashes.setdefault(key, r['split']) != r['split']:
                raise ValueError('Shared exact normalized view across train and development')
    return [r for r in rows if r['split']=='train'], [r for r in rows if r['split']=='development']


def weights(rows):
    human = Counter(r['genre'] for r in rows if r['label']==0)
    counts = Counter((r['genre'], r['source']) for r in rows if r['label']==1)
    models = Counter(g for g,_ in counts)
    values = []
    for r in rows:
        genre = r['genre']
        denom = models[genre]*counts[genre,r['source']] if r['label'] else human[genre]
        values.append(len(rows)*.5*human[genre]/sum(human.values())/denom)
    for label in [0,1]:
        for genre,n in human.items():
            actual = sum(w for r,w in zip(rows,values) if r['genre']==genre and r['label']==label)
            if not np.isclose(actual, len(rows)*.5*n/sum(human.values())):
                raise ValueError('Loss weights do not reproduce protocol')
    return np.array(values)


heading = re.compile(r'(?m)^[ \t]{0,3}#{1,6}[ \t]+')


def normalize(text):
    return ' '.join(heading.sub('', unicodedata.normalize('NFKC', text)).split())


def numeric(text):
    words = text.split()
    n = max(1,len(text))
    ls = text.splitlines()
    stripped = text.strip()
    return [np.log1p(len(words)), np.log1p(len(text)), np.log1p(len(ls)),
            np.log1p(sum(not line.strip() for line in ls)), sum(map(len,words))/max(1,len(words)),
            sum(c.isspace() for c in text)/n, sum(c.isdigit() for c in text)/n,
            sum(c.isupper() for c in text)/n, sum(unicodedata.category(c).startswith('P') for c in text)/n,
            len(heading.findall(text))/max(1,len(ls)), float(stripped[:1].isupper()),
            float(bool(re.search(r'''[.!?…]["'’”)\]]*$''', stripped)))]


def metrics(rows):
    h = sum(r['label']==0 for r in rows)
    g = len(rows)-h
    fp = sum(r['predicted'] for r in rows if r['label']==0)
    tp = sum(r['predicted'] for r in rows if r['label']==1)
    return dict(humans=h, generated=g, false_positives=fp, true_positives=tp,
                balanced_accuracy=((1-fp/h)+(tp/g))/2 if h and g else None)


def grouped_interval(rows, p):
    rng = np.random.default_rng(p['seed'])
    samples = []
    for label in [0,1]:
        groups = defaultdict(list)
        for r in rows:
            if r['label']==label:
                groups[r['group']].append(r['predicted']==label)
        units = np.array([[sum(v),len(v)] for v in groups.values()])
        draws = rng.integers(len(units),size=(p['bootstrap_replicates'],len(units)))
        sums = units[draws].sum(axis=1)
        samples.append(sums[:,0]/sums[:,1])
    return np.quantile(np.mean(samples,axis=0),[.025,.975]).tolist()


def evaluate(scores, dev, length, condition, control, p, predictions):
    rows = []
    for r,score in zip(dev,scores):
        rows.append({k:v for k,v in r.items() if k!='views'} |
                    dict(run=RUN,length=length,transform=condition,control=control,
                         score=float(score),predicted=int(score>=p['development_threshold'])))
    for row in rows:
        predictions.write(json.dumps(row)+'\n')
    slices = {}
    for field in ['genre','source','condition']:
        subsets = defaultdict(list)
        for r in rows:
            subsets[r[field]].append(r)
        slices[field] = {k:metrics(v) for k,v in sorted(subsets.items())}
    return dict(length=length,transform=condition,control=control,pooled=metrics(rows),
                pooled_interval=grouped_interval(rows,p),slices=slices,
                macro_genre_ba=float(np.mean([v['balanced_accuracy'] for v in slices['genre'].values()])))


def fit_arm(train, dev, w, length, condition, p, predictions):
    transform = normalize if condition=='layout_normalized' else str
    x = [transform(r['views'][length]) for r in train]
    xd = [transform(r['views'][length]) for r in dev]
    if set(x) & set(xd):
        raise ValueError('Identical transformed text across splits')
    num = np.array([numeric(s) for s in x])
    num_dev = np.array([numeric(s) for s in xd])
    scale = StandardScaler().fit(num, sample_weight=w)
    num, num_dev = scale.transform(num), scale.transform(num_dev)
    settings = p['tfidf']
    matrices = {'length':(num[:,:2],num_dev[:,:2]), 'format':(num,num_dev)}
    bundle = {'scale':scale, 'fits':{}}
    for control,analyzer,ngram in [('word','word','word_ngrams'),('character','char','char_ngrams')]:
        vectorizer = TfidfVectorizer(analyzer=analyzer,ngram_range=tuple(settings[ngram]),
                                     max_features=settings['max_features_per_branch'], min_df=settings['min_df'],
                                     sublinear_tf=settings['sublinear_tf'],dtype=np.float32)
        matrices[control] = vectorizer.fit_transform(x), vectorizer.transform(xd)
        bundle[control] = vectorizer
    matrices['word_character'] = tuple(hstack(pair,format='csr') for pair in zip(matrices['word'],matrices['character']))
    results = []
    y = [r['label'] for r in train]
    for control in p['controls']:
        model = LogisticRegression(**p['logistic'], random_state=p['seed'])
        features, dev_features = matrices[control]
        model.fit(features, y, sample_weight=w)
        bundle['fits'][control] = model
        scores = model.predict_proba(dev_features)[:,1]
        results.append(evaluate(scores,dev,length,condition,control,p,predictions))
    joblib.dump(bundle,PRIVATE/f'{length}-{condition}.joblib',compress=3)
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    p = json.loads(CONFIG.read_text())
    check(350*1024**2)
    train,dev = load(p)
    if (len(train),len(dev))!=(5409,887):
        raise ValueError('Unexpected frozen split counts')
    w = weights(train)
    PUBLIC.mkdir(parents=True,exist_ok=True)
    PRIVATE.mkdir(parents=True,exist_ok=True)
    result_path = PUBLIC/'metrics.json'
    if result_path.exists():
        raise FileExistsError('Completed immutable run exists')
    usage = []
    for rows,ws in [(train,w),(dev,[None]*len(dev))]:
        for r,weight in zip(rows,ws):
            usage.append({k:v for k,v in r.items() if k!='views'} |
                         dict(run=RUN,loss_weight=weight,view_sha256={k:digest(v.encode()) for k,v in r['views'].items()}))
    dump_rows(PUBLIC/'usage.jsonl',usage)
    results = []
    warnings.filterwarnings('error',category=ConvergenceWarning)
    with threadpool_limits(limits=1), (PUBLIC/'development-predictions.jsonl').open('w',encoding='utf-8',newline='\n') as out:
        for length in p['lengths']:
            for condition in p['conditions']:
                print(length,condition,flush=True)
                results.extend(fit_arm(train,dev,w,length,condition,p,out))
                out.flush()
    dump(result_path, dict(run=RUN,train_units=len(train),development_units=len(dev),results=results,
                           protocol_sha256=digest(CONFIG.read_bytes()),implementation_sha256=digest(Path(__file__).read_bytes()),
                           usage_sha256=digest((PUBLIC/'usage.jsonl').read_bytes()),
                           predictions_sha256=digest((PUBLIC/'development-predictions.jsonl').read_bytes()),
                           environment=dict(python=sys.version,platform=platform.platform(),sklearn=sklearn.__version__,
                                            numpy=np.__version__,scipy=scipy.__version__,joblib=joblib.__version__)))


if __name__=='__main__':
    main()
