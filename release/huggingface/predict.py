"""Analyze a local text file with the bundled Telltale scanner. No uploads."""
import argparse
import json
from pathlib import Path
from telltale_runtime import load_detector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--form', choices=['prose', 'verse'], default='prose')
    parser.add_argument('--short-text-policy', choices=['unsupported', 'whole'], default='unsupported')
    args = parser.parse_args()
    text = args.input.read_bytes().decode('utf-8-sig')
    backend = load_detector(args.model_dir)
    try:
        result = backend.analyze(dict(text=text, model_ids=list(backend.registry.models),
                                      window_words=200, form=args.form, short_text_policy=args.short_text_policy))
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    finally:
        backend.close()


if __name__ == '__main__':
    main()
