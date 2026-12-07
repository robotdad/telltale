# Telltale — Ettin C diagnostic results

This clean report contains no sample text, quotations or source-bearing prompts.

Model: `encoder-ettin-mixed-v3-c-epoch-1`. Cutoff: `0.999836535297546`.

These are previously opened diagnostic populations, not a fresh blind benchmark.
Scores are uncalibrated. Detection means any above-cutoff evidence, not percent authorship.

| Population | Documents | Scored | Unsupported | Human false flags / scored humans | AI detected / scored AI | AI character precision | AI character recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 9005 | 8004 | 1001 | 14/834 | 6229/7170 | 99.93% | 48.24% |
| primary_nonpoetry_clear | 7228 | 6291 | 937 | 8/699 | 5083/5592 | 99.95% | 50.13% |
| poetry | 1395 | 1395 | 0 | 6/135 | 905/1260 | 99.70% | 40.59% |

The overall row combines pure and mixed panels and includes unresolved-copy diagnostics.
The primary row excludes poetry and uses the recorded clear-copy subset. These rows overlap.
Human false flags concern wholly human documents; character precision/recall use span ancestry.
Unsupported short AI spans are excluded from scored-AI denominators.

The later backend audit found batch/padding-sensitive scores and highlights with unchanged
headline decisions on 492 checked documents. Exact inference replay must preserve batching.

Source: `data/experiments/ettin-mixed-v3-c/results/diagnostic-C-primary_prose_zero-metrics.json`.
Source SHA256: `8d76f8f8d021fefa6d19972ab8a594a43d6a5fa051ca321d9203db644fd7debb`.
Regenerate: `python -m prose_detector provenance clean-results --out release-staging/C-RESULTS.md`.
