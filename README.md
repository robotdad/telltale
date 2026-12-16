# Telltale

![Telltale](release/huggingface/telltale.png)

Tools for studying human and AI writing.

[Website](https://robotdad.github.io/telltale/) · [Model weights](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1) · [Quickstart](docs/QUICKSTART.md) · [Model versions](docs/MODEL-VERSIONS.md)

**For research and education only.** Telltale is an experimental model trained
and evaluated on a limited collection of English writing. Results may not
generalize beyond the authors, genres, generators and writing conditions studied.
It can falsely flag human writing and miss AI writing. Scores and highlights are
research signals, not proof of authorship or calibrated probabilities.

Do not use Telltale to grade or discipline students, determine academic misconduct,
authenticate literary provenance, or make publication, employment or other formal
decisions about people or their work. Reported results describe this study;
they are not independently validated production accuracy or a guarantee of reliable
detection in real-world use.

Telltale explores AI-writing evidence in human, generated and mixed documents,
with an overall judgement and text highlights. It runs locally through a web app
and API using the trained **Telltale v1.1 (expanded Ettin control, epoch 3)** model.

## Telltale Inkling v1.0 · experimental detector

[Run Inkling locally](docs/INKLING.md) · [Download the adapter and both heads](https://huggingface.co/robotdad/telltale-inkling-2-mini-v1.0) · [Compare the two published defaults](docs/INKLING-STUDY.md#published-defaults-side-by-side) · [Inference and evaluation code](prose_detector/inkling)

Can a looped language model locate short stretches of AI writing? We trained 86,016 adapter parameters on Inkling 2 Mini and compared four ways of turning word scores into highlights. The Inkling v1.0 default (`adaptive2`) detected **200 of 384** constructed insertions versus **86** for Telltale v1.1. On a different test of context-written mixtures it detected **179 of 227** versus **188** for v1.1. Short insertions were much easier to find at the beginning. These are limited English research results.

The separate command-line detector has been tested on an Apple M4 Max and an NVIDIA DGX Spark. It needs the upstream Inkling checkpoint and considerably more memory than the app model. The app still uses Telltale v1.1.

## Download the model and run the app

**[Model weights and standalone runtime on Hugging Face](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1)**

Start with **[the quickstart](docs/QUICKSTART.md)**: install an isolated environment,
download the pinned weights, and launch the app. No training, human corpus or paid
text-generation API is needed. The qualified runtime is Linux/Python 3.12 with an
NVIDIA CUDA/BF16 GPU; see the guide for requirements and hardware limits.
The [fresh deployment check](docs/public/FRESH-DEPLOYMENT.md) records an actual
new environment, model download and browser/API run.

Once installed and downloaded as described in the quickstart:

```bash
python -m prose_detector backend api serve \
  --model-dir local-data/models/telltale-v1.1 --port 8080
```

Open **http://127.0.0.1:8080** to paste text or drop a UTF-8 text/Markdown file.
The same process serves the API. An SSH tunnel lets you use a remote GPU server
from your own browser.

| What you want | Guide |
| --- | --- |
| Install and use the app or API | [Quickstart](docs/QUICKSTART.md) · [Model versions](docs/MODEL-VERSIONS.md) |
| Have an agent install or deploy it | [Agent deployment runbook](docs/AGENT-DEPLOYMENT.md) |
| Host it behind your own gateway | [Deployment](docs/DEPLOYMENT.md) |
| Understand scores and highlights | [Model card](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1), [API contract](docs/DETECTOR-BACKEND.md) |
| Reconstruct data or rerun experiments | [Reproducing the study](docs/REPRODUCING.md) |
| Inspect results and release scope | [Clean numeric results](docs/public/C-RESULTS.md), [source scope](docs/SOURCE-RELEASE.md) |

The app summarizes **AI-like evidence** by marked coverage, with raw scores,
cutoff and the any-evidence flag under **Details**. Scores are uncalibrated: they
are not percent likelihood of AI. Highlighted coverage is the fraction of characters
highlighted, not the true fraction written
by AI. Short inputs can be unsupported; batch/padding affects some BF16 scores
and highlight boundaries. The retained C cutoff is `0.999836535297546`.

MIT licensed original code/model contributions; upstream notices and source-corpus
terms remain separate. Model maintainers rebuilding or publishing artifacts can
use the [release maintenance guide](docs/HUGGING-FACE-RELEASE.md).

## Project map

| Location | Purpose |
| --- | --- |
| site/ | Public GitHub Pages landing page |
| prose_detector/ | Packaged acquisition, generation, training, evaluation, backend and release tools |
| tests/ | Automated checks, including synthetic privacy/export fixtures |
| configs/ | Study settings, registries and historical environment records |
| datasets/generated/briefs/ | Exact independent generation briefs, grouped by genre |
| data/collections/ | Frozen membership, source coordinates, hashes and split records; no human bodies |
| data/experiments/ | Selected numeric evaluation results and protocols |
| docs/public/ | Clean public-facing reports rebuilt without source text |
| scripts/windows/ | Copying-check helper and secure local key-entry helper |

Read the [source map](docs/SOURCE-MAP.md) and [provenance policy](docs/DATA-PROVENANCE.md)
for rights and collection rules. Membership is fixed by
[fixed-human-1000-v1](data/collections/fixed-human-1000-v1/freeze.json),
[mixed-human-600-v1.1](data/collections/mixed-human-600-v1.1/freeze.json), and
[generated-representative-v2](data/collections/generated-representative-v2/freeze.json).
A manifest's original `used_for_training` field is a collection-time statement;
actual use is established by subsequent experiment manifests.

Current generation recipes and exact prompts are in the
[generation record](docs/GENERATION-RECORD.md) and
[mixed collection record](docs/MIXED-COLLECTION-PLAN.md).
The [roadmap](docs/DETECTOR-ROADMAP.md) and [work record](docs/WORK-RECORD.md) record
future work and completed experiments.

Human text is not redistributed. Synthetic material requires complete provenance
and a copying/publication check. Mixed exports contain only reviewed AI spans,
human source references/coordinates and reconstruction recipes. Source-bearing
reports are not distributed. MIT covers Telltale original code/model contributions;
upstream source material retains its own terms.
