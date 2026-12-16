"""Optional standalone reference benchmark on the same texts, in the v1.1 environment."""

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import torch

from .__main__ import fixture


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model-dir", type=Path, required=True)
    args = ap.parse_args()
    sys.path.insert(0, str(args.model_dir.resolve()))
    from telltale_runtime import load_detector

    start = time.perf_counter()
    det = load_detector(str(args.model_dir))
    load = time.perf_counter() - start
    rows = []
    key = "encoder-ettin-expanded-control-epoch-3"
    for n in (200, 600, 1000):
        text = fixture(n)
        elapsed = []
        counts = []
        for _ in range(6):
            start = time.perf_counter()
            answer = det.analyze(
                {
                    "text": text,
                    "model_ids": [key],
                    "form": "prose",
                    "window_words": 200,
                    "short_text_policy": "unsupported",
                    "include_word_scores": True,
                }
            )["results"][key]
            torch.cuda.synchronize()
            elapsed.append(time.perf_counter() - start)
            if answer["threshold"] != 0.9998977001452742 or answer["scored_words"] != n:
                raise RuntimeError("Unexpected v1.1 result")
            counts.append(answer["highlighted_words"])
        rows.append(
            {
                "words": n,
                "first_s": elapsed[0],
                "warm_s": elapsed[1:],
                "median_s": statistics.median(elapsed[1:]),
                "stable": len(set(counts)) == 1,
                "highlighted_words": counts[0],
                "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                "allocator_peak_gib": torch.cuda.max_memory_allocated() / 2**30,
            }
        )
    det.close()
    print(
        json.dumps({"backend": "ettin", "load_s": load, "rows": rows}, allow_nan=False)
    )


if __name__ == "__main__":
    main()
