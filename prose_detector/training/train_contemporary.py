"""Compare classifiers on fixed contemporary train/validation/test groups."""
import hashlib
import json
import os
from pathlib import Path
import re
import time
import unicodedata
from prose_detector.common.storage import ROOT, check

os.environ['HF_HOME'] = str(ROOT / 'cache/huggingface')
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
REVISION = '8949b909ec900327062f0ebf497f51aef5e6f0c8'
MODEL = 'answerdotai/ModernBERT-base'


def normalize(text):
    text = unicodedata.normalize('NFKC', text)
    text = text.translate(str.maketrans({'\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u2014': '-', '\u2013': '-'}))
    text = re.sub(r'\s+([,.;:!?])', r'\1', text)
    text = re.sub(r'\b(\d+)\s+(st|nd|rd|th)\b', r'\1\2', text)
    return ' '.join(text.split())


def equal_window(text):
    words = normalize(text).split()
    if len(words) < 100:
        raise ValueError('Equal-length control needs at least 100 words')
    return ' '.join(words[:100]).rstrip('.,;:!?\"\x27)-')


def embeddings(texts):
    import numpy as np
    import torch
    from transformers import AutoConfig, AutoModel, AutoTokenizer
    torch.set_num_threads(8)
    config = AutoConfig.from_pretrained(MODEL, revision=REVISION, local_files_only=True)
    config.reference_compile = False
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL, revision=REVISION, config=config,
                                     local_files_only=True, attn_implementation='eager')
    model.eval()
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model.to(device)
    vectors, lengths = [], []
    with torch.inference_mode():
        for i in range(0, len(texts), 4):
            samples = texts[i:i+4]
            lengths.extend(len(tokenizer.encode(s)) for s in samples)
            batch = tokenizer(samples, padding=True, truncation=True, max_length=512, return_tensors='pt').to(device)
            hidden = model(**batch).last_hidden_state
            mask = batch['attention_mask'].unsqueeze(-1)
            pooled = (hidden * mask).sum(1) / mask.sum(1)
            vectors.append(pooled.cpu().numpy())
            print(f'Embedded {min(i+4, len(texts))}/{len(texts)}', flush=True)
    return np.concatenate(vectors), {'device': device, 'token_lengths': lengths,
        'truncated_rows': sum(n > 512 for n in lengths), 'max_tokens': 512}


def run():
    import joblib
    import numpy as np
    from sklearn.pipeline import Pipeline, FeatureUnion
    from sklearn.preprocessing import StandardScaler
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score, balanced_accuracy_score, confusion_matrix, log_loss
    root = ROOT / 'experiments/contemporary-v1'
    dataset = root / 'dataset.jsonl'
    rows = [json.loads(s) for s in dataset.read_text().splitlines()]
    splits = {s: [i for i, r in enumerate(rows) if r['split'] == s] for s in ('train','validation','test')}
    for s, indices in splits.items():
        if {rows[i]['label'] for i in indices} != {0, 1}:
            raise ValueError(f'Missing labels in {s}')
    for a, b in [('train','validation'), ('train','test'), ('validation','test')]:
        for key in ('author_ids', 'work', 'source_sha256', 'passage'):
            def values(split):
                return {v for i in splits[split] for v in (rows[i][key] if key == 'author_ids' else [rows[i][key]])}
            if values(a) & values(b):
                raise ValueError(f'Leakage between {a}/{b}: {key}')
        if {normalize(rows[i]['text']).casefold() for i in splits[a]} & {normalize(rows[i]['text']).casefold() for i in splits[b]}:
            raise ValueError('Cross-partition duplicate')
    check(250 * 1024 ** 2)
    out = root / 'trained'
    out.mkdir(exist_ok=False)
    labels = np.array([r['label'] for r in rows])
    raw = [r['text'] for r in rows]
    normalized = [normalize(t) for t in raw]
    equal = [equal_window(t) for t in raw]
    train, valid, test = (splits[s] for s in ('train','validation','test'))
    results, predictions = {}, []
    def fit_evaluate(name, make_model, x):
        best = None
        def take(indices):
            return x[indices] if isinstance(x, np.ndarray) else [x[i] for i in indices]
        trials = []
        for c in (.01, .1, 1.):
            model = make_model(c)
            model.fit(take(train), labels[train])
            probability = model.predict_proba(take(valid))[:,1]
            loss = log_loss(labels[valid], probability, labels=[0,1])
            trials.append({'C': c, 'validation_log_loss': loss})
            if best is None or loss < best[0]:
                best = (loss, c, model)
        loss, c, model = best
        probability = model.predict_proba(take(test))[:,1]
        predicted = (probability >= .5).astype(int)
        matrix = confusion_matrix(labels[test], predicted, labels=[0,1])
        results[name] = {'C': c, 'validation_trials': trials,
            'test_confusion_matrix': matrix.tolist(), 'test_roc_auc': roc_auc_score(labels[test], probability),
            'test_balanced_accuracy': balanced_accuracy_score(labels[test], predicted),
            'test_false_positive_rate': float(matrix[0,1] / matrix[0].sum()),
            'test_true_positive_rate': float(matrix[1,1] / matrix[1].sum())}
        joblib.dump(model, out / f'{name}.joblib')
        for i, score in zip(test, probability):
            predictions.append({'arm': name, 'passage': rows[i]['passage'], 'label': rows[i]['label'], 'score': float(score)})
        print(name, json.dumps(results[name]), flush=True)
    def tfidf(c):
        return Pipeline([('features', FeatureUnion([
            ('word', TfidfVectorizer(ngram_range=(1,2), max_features=20000, sublinear_tf=True)),
            ('char', TfidfVectorizer(analyzer='char', ngram_range=(3,5), max_features=20000, sublinear_tf=True))])),
            ('classifier', LogisticRegression(C=c, max_iter=1000, random_state=42))])
    def linear(c):
        return Pipeline([('scale', StandardScaler()), ('classifier', LogisticRegression(C=c, max_iter=1000, random_state=42))])
    fit_evaluate('length-control', linear, np.array([[len(t.split())] for t in raw]))
    fit_evaluate('tfidf-raw', tfidf, raw)
    fit_evaluate('tfidf-normalized', tfidf, normalized)
    fit_evaluate('tfidf-equal-length', tfidf, equal)
    start = time.monotonic()
    x, metadata = embeddings(normalized)
    np.save(out / 'embeddings.npy', x)
    fit_evaluate('modernbert-frozen', linear, x)
    equal_x, equal_metadata = embeddings(equal)
    np.save(out / 'equal-length-embeddings.npy', equal_x)
    fit_evaluate('modernbert-equal-length', linear, equal_x)
    report = {'dataset_sha256': hashlib.sha256(dataset.read_bytes()).hexdigest(),
        'split_rows': {k: len(v) for k,v in splits.items()},
        'encoder': {'model': MODEL, 'revision': REVISION, **metadata, 'seconds': time.monotonic()-start},
        'equal_length_control': {'words': 100, 'rule': 'First 100 normalized whitespace words, trailing punctuation stripped identically in both classes', **equal_metadata},
        'results': results, 'threshold': .5, 'calibrated': False,
        'limitations': ['Single source and one generator; no fiction or cross-generator validation',
            'Small author-disjoint cohort, one passage per document; test denominator must accompany metrics',
            'Authorship from distributed historical metadata, not independently authenticated manuscripts',
            'Frozen encoder with trained logistic head; backbone not fine-tuned',
            'C selected on validation log loss; test not used for selection; scores uncalibrated']}
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    (out / 'predictions.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in predictions), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    run()
