"""Score a local prose file with the trained frozen-ModernBERT readout."""
import argparse
import json
from pathlib import Path
from prose_detector.common.storage import ROOT
from prose_detector.training.train_contemporary import embeddings, equal_window


def main():
    import joblib
    parser = argparse.ArgumentParser()
    parser.add_argument('text_file', type=Path)
    args = parser.parse_args()
    text = args.text_file.read_text(encoding='utf-8-sig')
    model = joblib.load(ROOT / 'experiments/contemporary-v1/trained/modernbert-equal-length.joblib')
    features, metadata = embeddings([equal_window(text)])
    probability = float(model.predict_proba(features)[0, 1])
    print(json.dumps({'generated_class_score': probability, 'calibrated': False,
        'metadata': metadata, 'scope': 'Exploratory late-1990s Slate versus Llama 3.1 brief-based mirrors; not an authorship verdict'}, indent=2))


if __name__ == '__main__':
    main()
