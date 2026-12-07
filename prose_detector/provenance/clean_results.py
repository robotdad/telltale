"""Create a text-free public C result report from hash-bound numeric metrics."""
import argparse
import hashlib
import json
from pathlib import Path

from prose_detector.common.paths import REPO_ROOT


METRICS = REPO_ROOT / 'data/experiments/ettin-mixed-v3-c/results/diagnostic-C-primary_prose_zero-metrics.json'
MEASURES = ('documents', 'scored', 'unsupported', 'human_documents', 'human_false_flags', 'ai_documents', 'ai_detected', 'ai_character_precision', 'ai_character_recall')


def report(path=METRICS):
    raw = path.read_bytes()
    value = json.loads(raw)
    if value['model_id'] != 'encoder-ettin-mixed-v3-c-epoch-1':
        raise ValueError('Unexpected model ID')
    lines = ['# Telltale — Ettin C diagnostic results', '',
             'This clean report contains no sample text, quotations or source-bearing prompts.', '',
             'Model: `encoder-ettin-mixed-v3-c-epoch-1`. Cutoff: `' + str(value['cutoff']) + '`.', '',
             'These are previously opened diagnostic populations, not a fresh blind benchmark.',
             'Scores are uncalibrated. Detection means any above-cutoff evidence, not percent authorship.', '',
             '| Population | Documents | Scored | Unsupported | Human false flags / scored humans | AI detected / scored AI | AI character precision | AI character recall |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for key in ('overall', 'primary_nonpoetry_clear', 'poetry'):
        r = value[key]
        if any(type(r[k]) not in (int, float) for k in MEASURES):
            raise ValueError('Non-numeric metric')
        lines.append(f"| {key} | {r['documents']} | {r['scored']} | {r['unsupported']} | {r['human_false_flags']}/{r['human_documents']} | {r['ai_detected']}/{r['ai_documents']} | {r['ai_character_precision']:.2%} | {r['ai_character_recall']:.2%} |")
    lines += ['', 'The overall row combines pure and mixed panels and includes unresolved-copy diagnostics.',
              'The primary row excludes poetry and uses the recorded clear-copy subset. These rows overlap.',
              'Human false flags concern wholly human documents; character precision/recall use span ancestry.',
              'Unsupported short AI spans are excluded from scored-AI denominators.', '',
              'The later backend audit found batch/padding-sensitive scores and highlights with unchanged',
              'headline decisions on 492 checked documents. Exact inference replay must preserve batching.', '',
              'Source: `data/experiments/ettin-mixed-v3-c/results/diagnostic-C-primary_prose_zero-metrics.json`.',
              'Source SHA256: `' + hashlib.sha256(raw).hexdigest() + '`.',
              'Regenerate: `python -m prose_detector provenance clean-results --out release-staging/C-RESULTS.md`.', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    content = report()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(content)
    print('Wrote clean numeric report')


if __name__ == '__main__':
    main()
