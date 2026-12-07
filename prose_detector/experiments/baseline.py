"""Train a TF-IDF baseline on preassigned partitions, never resplit passages."""
import argparse
import hashlib
import json
from pathlib import Path
import joblib
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from prose_detector.common.storage import check


def run(dataset, out):
    rows = [json.loads(line) for line in dataset.read_text(encoding='utf-8').splitlines() if line]
    train = [r for r in rows if r['split'] == 'train']
    test = [r for r in rows if r['split'] == 'test']
    if not train or not test or {r['label'] for r in train} != {0, 1}:
        raise ValueError('Need fixed train/test partitions and both training labels')
    for field in ('author', 'work', 'source_sha256', 'passage'):
        a = {r[field] for r in train if r.get(field)}
        b = {r[field] for r in test if r.get(field)}
        if a & b:
            raise ValueError(f'Cross-partition overlap in {field}')
    normalized = lambda r: ' '.join(r['text'].casefold().split())
    if {normalized(r) for r in train} & {normalized(r) for r in test}:
        raise ValueError('Duplicate text across partitions')
    check(100 * 1024 ** 2)
    out.mkdir(parents=True, exist_ok=False)
    model = Pipeline([('features', FeatureUnion([
        ('word', TfidfVectorizer(ngram_range=(1, 2), max_features=30000, sublinear_tf=True)),
        ('char', TfidfVectorizer(analyzer='char', ngram_range=(3, 5), max_features=30000, sublinear_tf=True))])),
        ('classifier', LogisticRegression(max_iter=1000, random_state=42))])
    model.fit([r['text'] for r in train], [r['label'] for r in train])
    scores = model.predict_proba([r['text'] for r in test])[:, 1]
    predicted = (scores >= .5).astype(int)
    metrics = {'training_rows': len(train), 'test_rows': len(test),
        'dataset_sha256': hashlib.sha256(dataset.read_bytes()).hexdigest(),
        'confusion_matrix_labels_0_1': confusion_matrix([r['label'] for r in test], predicted, labels=[0, 1]).tolist(),
        'report': classification_report([r['label'] for r in test], predicted, output_dict=True, zero_division=0),
        'limitations': 'Fixed 0.5 threshold; uncalibrated; pilot results do not establish generalization.'}
    joblib.dump(model, out / 'model.joblib')
    (out / 'metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    (out / 'predictions.jsonl').write_text(''.join(json.dumps({'passage': r.get('passage'),
        'label': r['label'], 'score': float(s)}) + '\n' for r, s in zip(test, scores)), encoding='utf-8')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('dataset', type=Path)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    run(args.dataset, args.out)
