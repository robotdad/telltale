"""Evaluate aligned English JSONL locally. Output is aggregate only."""

import argparse
import json
from pathlib import Path

import numpy as np

from .detector import Detector, localize, words


def read_documents(file):
    """Each row has text, a kind and a list of disjoint AI word spans."""
    for line in file:
        r = json.loads(line)
        ws = words(r["text"])
        if len(ws) < 64:
            raise ValueError("Filter and report texts under 64 words separately")
        truth = np.zeros(len(ws), bool)
        for a, b in r["ai_spans"]:
            if not (0 <= a < b <= len(ws)) or truth[a:b].any():
                raise ValueError("Invalid or overlapping gold spans")
            truth[a:b] = True
        kind = "ai" if truth.all() else "mixed" if truth.any() else "human"
        if kind != r["kind"]:
            raise ValueError("Gold spans disagree with kind")
        yield ws, truth, kind


def evaluate(detector, rows, grouped=True):
    docs = list(rows)
    if not docs:
        raise ValueError("Empty evaluation panel")
    scores = detector.score_many([w for w, y, k in docs], grouped=grouped)
    report = {}
    for mode in detector.cfg["limits"]:
        panel = {}
        for (ws, truth, kind), (x, _) in zip(docs, scores, strict=True):
            mask = np.zeros(len(ws), bool)
            for a, b in localize(x, detector.cfg, detector.p, mode):
                mask[a:b] = True
            counts = {
                "documents": 1,
                "alerts": int(mask.any()),
                "hits": int((mask & truth).any()),
                "ai_words": int(truth.sum()),
                "human_words": int((~truth).sum()),
                "ai_found": int(mask[truth].sum()),
                "human_flagged": int(mask[~truth].sum()),
            }
            totals = panel.setdefault(kind, {})
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v
        report[mode] = panel
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["cuda", "mlx"], required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--single", action="store_true")
    parser.add_argument("panel", type=Path)
    args = parser.parse_args()
    with args.panel.open(encoding="utf8") as f:
        rows = list(read_documents(f))
    det = Detector(args.base, args.adapter, args.backend)
    print(json.dumps(evaluate(det, rows, grouped=not args.single), indent=2))


if __name__ == "__main__":
    main()
