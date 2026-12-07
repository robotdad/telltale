
"""Train and evaluate a matched character and word n-gram baseline."""
from prose_detector.common.paths import CONFIG_DIR

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import mean

from prose_detector.models.local_model import Ollama


def passages(root, manifest):
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    authors = {entry["author"] for entry in entries}
    if len(authors) < 4:
        raise ValueError("Use at least four independent authors.")
    held_out = set(sorted(authors)[-2:])
    result = []
    for entry in entries:
        path = root / f'{entry["id"]}.txt'
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig")
        paragraphs = []
        for paragraph in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
            cleaned = " ".join(paragraph.split())
            if 150 <= len(cleaned.split()) <= 320 and re.search(r"[.!?][”\"']?$", cleaned):
                paragraphs.append(cleaned)
        if len(paragraphs) < 3:
            raise ValueError(f"Too few eligible paragraphs in {path}")
        for index in (len(paragraphs) // 4, len(paragraphs) // 2, len(paragraphs) * 3 // 4):
            result.append({
                **entry, "passage": f'{entry["id"]}:{index}', "text": paragraphs[index],
                "split": "test" if entry["author"] in held_out else "train",
                "source": f'https://www.gutenberg.org/ebooks/{entry["id"]}',
                "license": "Underlying work public domain in the United States",
                "language": "en", "source_sha256": hashlib.sha256(raw).hexdigest(),
                "cleaning": "Local cleaned Gutenberg copy, whitespace collapsed, no manual OCR review",
            })
    train = {row["text"] for row in result if row["split"] == "train"}
    test = {row["text"] for row in result if row["split"] == "test"}
    if train & test:
        raise ValueError("Duplicate human passages across partitions")
    return result


def features(text):
    normalized = " ".join(text.lower().split())
    words = re.findall(r"\b[\w']+\b", normalized)
    chars = ("char:" + normalized[i:i + 4] for i in range(len(normalized) - 3))
    bigrams = ("word:" + a + " " + b for a, b in zip(words, words[1:]))
    return Counter(chars) + Counter(bigrams)


def train_baseline(rows):
    counts = [Counter(), Counter()]
    for row in rows:
        if row["split"] == "train":
            counts[row["label"]].update(features(row["text"]))
    vocabulary = counts[0].keys() | counts[1].keys()
    totals = [sum(count.values()) + len(vocabulary) for count in counts]
    return {
        term: math.log((counts[1][term] + 1) / totals[1])
        - math.log((counts[0][term] + 1) / totals[0])
        for term in sorted(vocabulary)
    }


def score(text, weights):
    terms = features(text)
    known = sum(count for term, count in terms.items() if term in weights)
    margin = sum(count * weights.get(term, 0) for term, count in terms.items()) / max(known, 1)
    return 1 / (1 + math.exp(-margin))


def evaluate(rows):
    positives = [row["score"] for row in rows if row["label"] == 1]
    negatives = [row["score"] for row in rows if row["label"] == 0]
    thresholds = []
    for threshold in (0.45, 0.50, 0.55):
        tp = sum(value >= threshold for value in positives)
        fp = sum(value >= threshold for value in negatives)
        thresholds.append({"threshold": threshold, "precision": tp / (tp + fp) if tp + fp else None,
                           "recall": tp / len(positives), "false_positive_rate": fp / len(negatives)})
    return {
        "human": len(negatives), "generated": len(positives),
        "auroc": mean((p > n) + 0.5 * (p == n) for p in positives for n in negatives),
        "thresholds": thresholds, "score_is_calibrated": False,
        "mean_words": {str(label): mean(len(row["text"].split()) for row in rows if row["label"] == label)
                       for label in (0, 1)},
    }


def run(args):
    source = passages(args.corpus, args.manifest)
    model = Ollama(args.endpoint, args.model)
    test_model = Ollama(args.endpoint, args.test_model) if args.test_model else model
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "human-manifest.json").write_text(json.dumps(source, indent=2), encoding="utf-8")
    rows = []
    with (args.out / "dataset.jsonl").open("x", encoding="utf-8") as log:
        for index, row in enumerate(source):
            length = len(row["text"].split())
            model_for_row = model if row["split"] == "train" else test_model
            prompt = (
                f"Write a new standalone {row['genre']} passage of about {length} words. "
                "Follow the source's subject, events, perspective and register. Recompose the passage "
                "in original sentences. Output only prose with no title, notes or code fences.\n\n"
                + row["text"]
            )
            result = model_for_row.generate(prompt, args.seed + index, 640)
            if not result["text"]:
                raise ValueError(f"Empty generation for {row['passage']}")
            human = {**row, "label": 0}
            mirror = {**row, **result, "label": 1}
            for item in (human, mirror):
                log.write(json.dumps(item) + "\n")
                log.flush()
                rows.append(item)
    evaluate_dataset(rows, args.out)


def evaluate_dataset(rows, out):
    groups = {}
    for row in rows:
        if row["split"] not in {"train", "test"}:
            raise ValueError(f"Unknown split for {row['passage']}")
        pair_key = (row["passage"], row["author"], row["split"])
        groups.setdefault(pair_key, []).append(row["label"])
    if any(sorted(labels) != [0, 1] for labels in groups.values()):
        raise ValueError("Each passage must have exactly one human and one mirror row.")
    if len({key[0] for key in groups}) != len(groups):
        raise ValueError("Passage metadata differs between matched rows.")
    train_authors = {row["author"] for row in rows if row["split"] == "train"}
    test_authors = {row["author"] for row in rows if row["split"] == "test"}
    if not train_authors or not test_authors:
        raise ValueError("Both training and test partitions must be populated.")
    if train_authors & test_authors:
        raise ValueError("Author leakage across partitions")
    weights = train_baseline(rows)
    predictions = [{**row, "score": score(row["text"], weights)}
                   for row in rows if row["split"] == "test"]
    metrics = {**evaluate(predictions), "train_authors": sorted(train_authors),
               "test_authors": sorted(test_authors)}
    for name, obj in (("weights", weights), ("predictions", predictions), ("metrics", metrics)):
        with (out / f"{name}.json").open("x", encoding="utf-8") as output:
            json.dump(obj, output, indent=2)
    print(json.dumps(metrics, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pilot = commands.add_parser("pilot")
    pilot.add_argument("--corpus", type=Path, required=True)
    pilot.add_argument("--manifest", type=Path, default=(CONFIG_DIR / 'corpus.json'))
    pilot.add_argument("--out", type=Path, required=True)
    pilot.add_argument("--endpoint", default="http://127.0.0.1:11543")
    pilot.add_argument("--model", default="llama3.1:latest")
    pilot.add_argument("--test-model")
    pilot.add_argument("--seed", type=int, default=6321)
    replay = commands.add_parser("replay")
    replay.add_argument("dataset", type=Path)
    replay.add_argument("--out", type=Path, required=True)
    classify = commands.add_parser("score")
    classify.add_argument("weights", type=Path)
    classify.add_argument("passage", type=Path)
    args = parser.parse_args()
    if args.command == "pilot":
        run(args)
    elif args.command == "replay":
        rows = [json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines()]
        args.out.mkdir(parents=True, exist_ok=False)
        evaluate_dataset(rows, args.out)
    else:
        weights = json.loads(args.weights.read_text(encoding="utf-8"))
        print(score(args.passage.read_text(encoding="utf-8"), weights))


if __name__ == "__main__":
    main()
