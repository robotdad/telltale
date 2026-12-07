# Telltale

![Telltale](release/huggingface/telltale.png)

Tools for studying human and AI writing.

Telltale detects AI-writing evidence in human, generated and mixed documents,
with an overall judgement and text highlights. It runs locally through a web app
and API using the trained **Ettin C, epoch 1** model.

## Download the model and run the app

**[Model weights and standalone runtime on Hugging Face](https://huggingface.co/robotdad/telltale-ettin-400m-v1)**

Start with **[the quickstart](docs/QUICKSTART.md)**: install an isolated environment,
download the pinned weights, and launch the app. No training, human corpus or paid
text-generation API is needed. The qualified runtime is Linux/Python 3.12 with an
NVIDIA CUDA/BF16 GPU; see the guide for requirements and hardware limits.
The [fresh deployment check](docs/public/FRESH-DEPLOYMENT.md) records an actual
new environment, model download and browser/API run.

Once installed and downloaded as described in the quickstart:

```bash
python -m prose_detector backend api serve \
  --model-dir local-data/models/telltale-v1 --port 8080
```

Open **http://127.0.0.1:8080** to paste text or drop a UTF-8 text/Markdown file.
The same process serves the API. An SSH tunnel lets you use a remote GPU server
from your own browser. Both source and model are private during owner review.

| What you want | Guide |
| --- | --- |
| Install and use the app or API | [Quickstart](docs/QUICKSTART.md) |
| Have an agent install or deploy it | [Agent deployment runbook](docs/AGENT-DEPLOYMENT.md) |
| Host it behind your own gateway | [Deployment](docs/DEPLOYMENT.md) |
| Understand scores and highlights | [Model card](https://huggingface.co/robotdad/telltale-ettin-400m-v1), [API contract](docs/DETECTOR-BACKEND.md) |
| Reconstruct data or rerun experiments | [Reproducing the study](docs/REPRODUCING.md) |
| Inspect results and release scope | [Clean numeric results](docs/public/C-RESULTS.md), [source scope](docs/SOURCE-RELEASE.md) |

An **AI detected** headline means evidence exceeded the selected checkpoint's
cutoff. Scores are uncalibrated: they are not percent likelihood of AI. Highlighted
coverage is the fraction of characters highlighted, not the true fraction written
by AI. Short inputs can be unsupported; batch/padding affects some BF16 scores
and highlight boundaries. The retained C cutoff is `0.999836535297546`.

MIT licensed original code/model contributions; upstream notices and source-corpus
terms remain separate. Model maintainers rebuilding or publishing artifacts can
use the [release maintenance guide](docs/HUGGING-FACE-RELEASE.md).

## Project map

| Location | Purpose |
| --- | --- |
| prose_detector/ | Packaged acquisition, generation, training, evaluation, backend and release tools |
| tests/ | Automated checks, including synthetic privacy/export fixtures |
| configs/ | Study settings, registries and historical environment records |
| datasets/generated/briefs/ | Exact independent generation briefs, grouped by genre |
| data/collections/ | Frozen membership, source coordinates, hashes and split records; no human bodies |
| data/experiments/ | Recorded metrics, protocols, error IDs and run receipts |
| docs/public/ | Clean public-facing reports rebuilt without source text |
| docs/research/, docs/history/ | Private historical evidence; excluded from the source distribution |
| scripts/windows/ | Copying-check helper and secure local key-entry helper |
| local-data/ | Ignored human originals/excerpts, mixed documents, private reports, provider captures and caches |
| release-staging/ | Ignored inventories and reviewed export candidates; never automatically published |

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
The [roadmap](docs/DETECTOR-ROADMAP.md) and [work record](docs/WORK-RECORD.md) retain
future work and execution history. Older claims that training has not started
refer to their recorded date, not the current project.

Human text is not redistributed. Synthetic material requires complete provenance
and a copying/publication check. Mixed exports contain only reviewed AI spans,
human source references/coordinates and reconstruction recipes. Source-bearing
reports remain private; publish newly generated clean reports instead. MIT is selected for Telltale original code/model contributions; upstream source
material retains its own terms. This local Git history is not an
approved public release; publication remains a separate user decision.
