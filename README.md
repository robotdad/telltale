# Telltale

![Telltale](release/huggingface/telltale.png)

Tools for studying human and AI writing.

Research code for detecting human and generated writing, including mixed documents
and character highlights. The current app uses **Ettin C, epoch 1**, a trained
encoder with a token classification head. Gemma and earlier Ettin runs are retained
comparisons.

Start with [source distribution and scope](docs/SOURCE-RELEASE.md),
[reproducing the study](docs/REPRODUCING.md),
[release review and remaining gaps](docs/RELEASE-REVIEW.md), and the
[clean numeric results](docs/public/C-RESULTS.md).
These describe the current state; dated research and historical records explain
how it was reached and do not define a new run.

MIT licensed original code; upstream and source-corpus terms remain separate.
The [Hugging Face release guide](docs/HUGGING-FACE-RELEASE.md) and
[model card](release/huggingface/README.md) describe the model artifact and release workflow.

## Use the detector

Install the package in an isolated environment: `python -m pip install -e .`.
Run `python -m prose_detector --help` to discover commands. This minimal install
supports offline metadata/release tools; it does not install a qualified GPU stack
or download weights. See the reproduction guide for the current environment gap.

The [backend contract](docs/DETECTOR-BACKEND.md) describes scripts and HTTP inference;
the [frontend guide](docs/DETECTOR-FRONTEND.md) describes text/file input and exact
highlights. [Deployment](docs/DEPLOYMENT.md) describes operator-configured serving.
Private operations and deployment receipts are excluded from publication.

An **AI detected** headline means evidence exceeded the selected checkpoint's
cutoff. Highlighted coverage is the fraction of input characters highlighted;
it is neither AI probability nor the true fraction written by AI. C's conservative
cutoff is `0.999836535297546`. Scores are uncalibrated, short inputs can be unsupported,
and batch/padding affects some BF16 scores and highlight boundaries.

The [brand guide](docs/BRAND.md) records the approved vector artwork and naming.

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
| docs/research/, docs/history/ | Research and historical evidence; not current execution instructions or an approved publication set |
| scripts/windows/ | Existing Windows operations helpers; see their status (retained study record; outside this distribution) |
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
