"""Local-only Inkling detector. All intervals use zero-based half-open word offsets."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path

import numpy as np

WEIGHTS = "dc46623a3449d899fc42c7119ead9a08aa608a4e6c7becc8dc688207babc02dc"
CONFIG = "b09c05f36aef930b6ad5de79d1ed8874093aadae4edc82b84e2feb8e6be61098"
TOKENIZER = "7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6"


def check(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected file hash for {path.name}")


def load_bundle(folder):
    from safetensors.numpy import load_file

    cfg = Path(folder) / "detector.json"
    file = Path(folder) / "detector.safetensors"
    check(cfg, CONFIG)
    check(file, WEIGHTS)
    return json.loads(cfg.read_bytes()), load_file(str(file))


def words(text):
    return [
        t
        for t in unicodedata.normalize("NFKC", text).split()
        if len(t) > 6 or t.strip("#")
    ]


def chunks(ws, tokenizer):
    a = 0
    while a < len(ws):
        text = " ".join(ws[a:])
        enc = tokenizer.encode(text, add_special_tokens=False)
        b = len(ws)
        if len(enc.ids) > 2048:
            b = a + text[: enc.offsets[2046][0]].count(" ")
            while (
                b > a
                and len(
                    tokenizer.encode(" ".join(ws[a:b]), add_special_tokens=False).ids
                )
                > 2048
            ):
                b -= 1
            if b - a <= 32:
                raise ValueError("Too few words fit in a chunk")
        yield a, b
        if b == len(ws):
            break
        a += (b - a) // 2


def encode(ws, tok):
    text = " ".join(ws)
    enc = tok.encode(text, add_special_tokens=False)
    m = np.full(len(text), -1, dtype=np.int32)
    for i, w in enumerate(re.finditer(r"\S+", text)):
        m[w.start() : w.end()] = i
    pairs = []
    for j, (a, b) in enumerate(enc.offsets):
        z = m[a:b]
        z = z[z >= 0]
        if len(z):
            pairs.extend((j, t) for t in range(z[0], z[-1] + 1))
    idx, wi = np.asarray(pairs, dtype=np.int32).T
    if not np.array_equal(np.unique(wi), np.arange(len(ws))) or (np.diff(wi) < 0).any():
        raise ValueError("Token alignment failed")
    return enc.ids, idx, wi


def blocks(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def candidates(x, cfg, mode):
    limit = cfg["limits"][mode]
    accepted = np.zeros(len(x), bool)
    for size, threshold in cfg["thresholds"].items():
        k = int(size)
        adaptive = mode.startswith("adaptive")
        if len(x) < k or (not adaptive and k != 32):
            continue
        z = np.lib.stride_tricks.sliding_window_view(x, k).mean(-1)
        union = np.convolve((z >= threshold).astype(int), np.ones(k)) > 0
        for i, j in blocks(union):
            v = z[i : j - k + 1]
            strength = np.maximum(v - threshold, 0).sum()
            if adaptive:
                strength /= k
            elif mode in ("peak2", "original"):
                strength = v.max()
            if strength >= limit:
                accepted[i:j] = True
    return accepted


def boundary(x, p):
    """Two-sided GRU, evaluated locally in NumPy without a second framework."""

    def direction(suffix, indices):
        def w(name):
            return p["rnn." + name + "_l0" + suffix]

        u = (x.astype("f")[:, None] / 3) * w("weight_ih").T + w("bias_ih")
        h = np.zeros(16, dtype="f")
        result = np.empty((len(x), 16), dtype="f")
        for i in indices:
            v = w("weight_hh") @ h + w("bias_hh")
            gates = 1 / (1 + np.exp(-np.clip(u[i, :32] + v[:32], -80, 80)))
            n = np.tanh(u[i, 32:] + gates[:16] * v[32:])
            h = n + gates[16:] * (h - n)
            result[i] = h
        return result

    state = np.hstack(
        [direction("", range(len(x))), direction("_reverse", reversed(range(len(x))))]
    )
    return (state @ p["out.weight"].T + p["out.bias"]).ravel()


def localize(x, cfg, p, mode):
    accepted = candidates(x, cfg, mode)
    if not accepted.any():
        return []
    signal = boundary(x, p)
    spans = []
    for a, b in blocks(accepted):
        s = np.r_[0.0, np.cumsum(signal[a:b].astype(float) - cfg["penalty"])]
        low = np.minimum.accumulate(s[:-1])
        delta = s[1:] - low
        choices = np.flatnonzero(delta == delta.max())
        starts = np.maximum.accumulate(
            np.where(np.r_[True, low[1:] < low[:-1]], np.arange(b - a), 0)
        )
        j = choices[np.argmax(choices + 1 - starts[choices])]
        spans.append([int(a + starts[j]), int(a + j + 1)])
    return spans


class Detector:
    def __init__(self, base, adapter, backend):
        from tokenizers import Tokenizer

        from .backends import Apple, Spark

        self.cfg, self.p = load_bundle(adapter)
        path = Path(base) / "tokenizer.json"
        check(path, TOKENIZER)
        self.tokenizer = Tokenizer.from_file(str(path))
        self.engine = {"mlx": Apple, "cuda": Spark}[backend](Path(base), self.p)

    def score_many(self, documents, grouped=False):
        # grouped=True reproduces length bucketing for research panels.
        todo = []
        pieces = []
        totals = [np.zeros(len(w)) for w in documents]
        counts = [np.zeros(len(w)) for w in documents]
        sizes = [0] * len(documents)
        for i, ws in enumerate(documents):
            if len(ws) < 64:
                raise ValueError("At least 64 canonical words required")
            for a, b in chunks(ws, self.tokenizer):
                ids, idx, wi = encode(ws[a:b], self.tokenizer)
                sizes[i] += len(ids)
                todo.append((i, a, b, ids, idx, wi))
        # Accumulate in length order, as in the original MLX job.
        todo.sort(key=lambda t: len(t[3]))
        for lo, hi, bs in [(0, 400, 8), (400, 768, 4), (768, 1152, 3), (1152, 2048, 1)]:
            jobs = [v for v in todo if lo < len(v[3]) <= hi]
            bs = bs if grouped else 1
            for pos in range(0, len(jobs), bs):
                batch = jobs[pos : pos + bs]
                n = ((max(len(t[3]) for t in batch) + 31) // 32) * 32
                logits = self.engine([t[3] + [0] * (n - len(t[3])) for t in batch])
                if not np.isfinite(logits).all():
                    raise ValueError("Non-finite logits")
                for row, (i, a, b, ids, idx, wi) in enumerate(batch):
                    values = np.add.reduceat(
                        logits[row, idx], np.flatnonzero(np.r_[True, np.diff(wi) != 0])
                    )
                    values /= np.bincount(wi).astype("f")
                    pieces.append((i, a, b, values))
        for i, a, b, values in sorted(pieces, key=lambda row: row[:2]):
            use = (counts[i][a:b] == 0) | (np.arange(b - a) >= 32)
            totals[i][a:b] += values * use
            counts[i][a:b] += use
        if any((c == 0).any() for c in counts):
            raise ValueError("Incomplete word scores")
        return [(t / c, n) for t, c, n in zip(totals, counts, sizes, strict=True)]

    def analyze(self, text, mode=None):
        ws = words(text)
        mode = mode or self.cfg["default"]
        if mode not in self.cfg["limits"]:
            raise ValueError("Unknown rule")
        x, tokens = self.score_many([ws])[0]
        spans = localize(x, self.cfg, self.p, mode)
        return {
            "mode": mode,
            "words": len(ws),
            "tokens": tokens,
            "spans": spans,
            "highlighted_words": sum(b - a for a, b in spans),
        }
