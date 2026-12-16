"""CLI for one document or a repeatable batch-one benchmark."""

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

from .detector import Detector


def fixture(n):
    # Original, deterministic timing inputs. No study passages or labels.
    lines = [
        "On Thursday the library opened early for a visit from the local school.",
        "A volunteer wheeled a narrow trolley between the shelves and stopped at the atlas.",
        "From the window we could see a bicycle leaning against the brick wall.",
        "Each visitor copied a street name onto a small card for the afternoon walk.",
        "When the bell sounded, a child asked where the old bridge had gone.",
        "Nobody had noticed that the map was printed before the river changed course.",
    ]
    return " ".join(((" ".join(lines) + " ") * (n // 60 + 1)).split()[:n])


def benchmark(detector, mode, repeats):
    records = []
    for n in (200, 600, 1000):
        text = fixture(n)
        start = time.perf_counter()
        ref = detector.analyze(text, mode)
        first = time.perf_counter() - start
        elapsed = []
        stable = True
        for _ in range(repeats):
            start = time.perf_counter()
            r = detector.analyze(text, mode)
            elapsed.append(time.perf_counter() - start)
            stable &= r == ref
        records.append(
            {
                "words": n,
                "tokens": ref["tokens"],
                "first_s": first,
                "warm_s": elapsed,
                "median_s": statistics.median(elapsed),
                "stable": stable,
                "highlighted_words": ref["highlighted_words"],
                "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                "allocator_peak_gib": detector.engine.peak(),
            }
        )
    return records


def main():
    ap = argparse.ArgumentParser(
        description="Telltale Inkling v1.0, experimental English detector"
    )
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--adapter", type=Path, required=True)
    ap.add_argument("--backend", choices=["mlx", "cuda"], required=True)
    ap.add_argument("--mode", default="adaptive2")
    ap.add_argument("--benchmark", action="store_true")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--file", type=Path)
    args = ap.parse_args()
    if args.repeats < 1:
        ap.error("Positive repeat count required")
    start = time.perf_counter()
    detector = Detector(args.base, args.adapter, args.backend)
    load = time.perf_counter() - start
    if args.benchmark:
        out = {
            "backend": args.backend,
            "mode": args.mode,
            "load_s": load,
            "metadata": detector.engine.metadata,
            "rows": benchmark(detector, args.mode, args.repeats),
        }
    else:
        text = args.file.read_text(encoding="utf8") if args.file else sys.stdin.read()
        out = detector.analyze(text, args.mode)
    print(json.dumps(out, allow_nan=False))


if __name__ == "__main__":
    main()
