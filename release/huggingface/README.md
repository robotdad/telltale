---
language:
- en
license: mit
base_model: jhu-clsp/ettin-encoder-400m
base_model_relation: finetune
pipeline_tag: token-classification
library_name: transformers
tags:
- telltale
- ai-text-detection
- mixed-authorship
- modernbert
- custom-code
- research
model-index:
- name: Telltale Ettin 400M v1
  results: []
---

# Telltale Ettin 400M v1

![Telltale](telltale.png)

**For research and education only.** This experimental model was trained and
evaluated on a limited collection of English writing. Results may not generalize
beyond the authors, genres, generators and writing conditions studied. It can
falsely flag human writing and miss AI writing. Scores and highlights are research
signals, not proof of authorship or calibrated probabilities.

Do not use it to grade or discipline students, determine academic misconduct,
authenticate literary provenance, or make publication, employment or other formal
decisions about people or their work. Reported results describe this study;
they are not independently validated production accuracy or a guarantee of reliable
detection in real-world use.

**Tools for studying human and AI writing.** A fine-tuned Ettin 400M encoder with
a direct two-class linear token head for provenance-evidence detection in English
human, generated and mixed passages. This release contains the mixed-training C epoch 1
checkpoint and its document-scoring runtime.

[Model and inference code](https://huggingface.co/robotdad/telltale-ettin-400m-v1) ·
[Files and versions](https://huggingface.co/robotdad/telltale-ettin-400m-v1/tree/main) ·
[MIT license](https://huggingface.co/robotdad/telltale-ettin-400m-v1/blob/main/LICENSE)

Explore the [Telltale website](https://robotdad.github.io/telltale/).
To run the web app and API with these weights, follow the
[app quickstart](https://github.com/robotdad/telltale/blob/main/docs/QUICKSTART.md).
The [source repository](https://github.com/robotdad/telltale) also includes an
[agent deployment runbook](https://github.com/robotdad/telltale/blob/main/docs/AGENT-DEPLOYMENT.md).
No training corpus or retraining is needed for inference.

## What the scores mean

Token class 0 is HUMAN and class 1 is AI. These labels describe training ancestry;
the softmax outputs are **uncalibrated model evidence**, not measured probabilities
that a person used AI. Telltale aggregates subword scores to words, averages evidence
across covering windows, then uses the maximum covered-word score for the document.
At the retained cutoff `0.999836535297546`, any above-cutoff evidence yields
**AI detected**. Highlighted-character coverage is neither authorship probability
nor the true proportion written by AI. No detected evidence does not prove human
origin. Highlights localize evidence and do not explain the linguistic cause.

## Architecture and lineage

| Item | Identity |
| --- | --- |
| Research checkpoint | encoder-ettin-mixed-v3-c-epoch-1 |
| Base encoder | jhu-clsp/ettin-encoder-400m |
| Base revision | 7662476d60abb071a5bd319c9f3074f3072c062d |
| Original checkpoint SHA256 | 1a0a5988660f785a0b1cbc5815c56810e69fb491d9ffda107c04d6bd8accc051 |
| Initialization | B epoch 2 encoder; binary passage head discarded |
| B checkpoint SHA256 | 0691bcd109128604ba2dceb21ac82f708a6f635f5dd1a3824e7c202e438c701b |
| Head | Linear(hidden_size 1024, classes 2), directly on encoder final hidden states |
| Stored weights | Full fine-tuned encoder and head, FP32 safetensors; no optimizer/RNG/training examples |

Stock ModernBERT token classification includes another nonlinear prediction head.
Substituting that architecture would change the detector. The included
`modeling_telltale.py` preserves the trained encoder+linear-head architecture and
is registered for Hugging Face Auto classes. Inspect this small source file and
pin the downloaded model revision when using `trust_remote_code=True`.

## Installation and use

Training and inference qualification used an **NVIDIA DGX Spark** with an NVIDIA
GB10 Grace Blackwell Superchip and 128 GB of unified memory. The qualified software
versions are Python 3.12.3, Torch 2.14.1+cu130, Transformers 5.14.1,
safetensors 0.8.0 and huggingface-hub 1.33.0. See environment.json and requirements.txt.
Install the dependencies in an isolated environment, selecting a compatible
PyTorch CUDA build for your hardware. The included requirements.txt pins the
library versions; environment.json records the qualified CUDA build. Downloading
the model does not provision a hosted inference service.

### Resource estimates

The 394.8M-parameter FP32 weights occupy about 1.58GB (1.47GiB). The synthetic export/
parity process peaked at 1.80GB of PyTorch-allocated GPU memory and 5.31GiB host RSS.
Those measurements are process-specific and omit some driver/context overhead;
they are not a universal minimum or a full application memory benchmark.

| Configuration | Expected suitability | Validation |
| --- | --- | --- |
| NVIDIA GPU with 6-8GB VRAM; 16GB host RAM | Comfortable estimated target for 200-word inference windows | Consumer GPU not benchmarked |
| NVIDIA GPU with 4GB VRAM | Plausible with small batches | Untested; headroom may be limited |
| CPU with 16GB RAM | Raw model size is manageable; throughput requires measurement | Document wrapper currently requires CUDA |
| Apple Silicon/MPS | Backend adaptation and numerical checks required | Untested |

The DGX Spark is not required by the model architecture. Only the recorded CUDA/
BF16/SDPA path is qualified at the retained cutoff. Different devices, precision,
padding or batching can change evidence near that cutoff; benchmark and requalify
before interpreting other-backend outputs as equivalent. No consumer-device latency
or training-throughput claim is made here.

### Document scores and highlights

From the downloaded model directory:

```python
from pathlib import Path
from telltale_runtime import load_detector

backend = load_detector(Path('.'))
try:
    text = Path('my-writing.txt').read_text(encoding='utf-8')
    result = backend.analyze({
        'text': text,
        'model_ids': ['encoder-ettin-mixed-v3-c-epoch-1'],
        'window_words': 200,
    })
    print(result)
finally:
    backend.close()
```

Or run `python predict.py --model-dir . --input my-writing.txt`.
The wrapper returns document score, presence flag, coverage and exact source/UTF-16
highlight coordinates without echoing input text. This path uses CUDA/BF16 and SDPA.
CPU/other hardware/precision is not qualified at this document operating point.
No requests are sent to an LLM or detector provider; the model runs locally.

### Token logits only

```python
import torch
from transformers import AutoTokenizer, AutoModelForTokenClassification

tokenizer = AutoTokenizer.from_pretrained('.', local_files_only=True, trust_remote_code=True)
model = AutoModelForTokenClassification.from_pretrained(
    '.', trust_remote_code=True, local_files_only=True,
    dtype=torch.float32, attn_implementation='sdpa',
).cuda().eval()
encoded = tokenizer('An invented example sentence.', return_tensors='pt').to('cuda')
with torch.inference_mode(), torch.autocast('cuda', dtype=torch.bfloat16):
    logits = model(**encoded).logits.float().cpu()
    evidence = logits.double().softmax(-1)[..., 1]
```

This short example demonstrates loading, not a supported document verdict. Raw
Auto-class token predictions or a generic token-classification pipeline do not
reproduce Telltale normalization, windows, word evidence or document aggregation.
A Hub inference widget/provider is not configured for this custom document policy.

### Download a versioned snapshot

```python
from huggingface_hub import HfApi, snapshot_download

repo_id = 'robotdad/telltale-ettin-400m-v1'
revision = HfApi().model_info(repo_id).sha
model_directory = snapshot_download(repo_id, revision=revision)
print(model_directory, revision)
```

Record the returned commit with an analysis so the same model/code version can be
loaded again. Run predict.py from that downloaded directory or load its bundled
telltale_runtime package as shown above. The HF repository includes the custom
head, normalization, scanner and numeric evaluation records needed for inference.

## Inputs and inference policy

Primary experiments use nominal 200-word, sentence-aligned overlapping windows,
with a 90-110% band and half-window stride; tail coverage is explicit. Prose below
180 words is unsupported by default, not classified human. Short poetry/letters
can be explored using explicit whole-short handling, with separately qualified
claims. The trained token context limit is 7,999 tokens; the loader refuses excess
input rather than silently truncating it. Longer documents are scanned in windows.
The 500-word view is a comparison, not a separately trained C checkpoint.

Input normalization is NFKC, whitespace collapse and removal of standalone ATX
heading markers, while preserving punctuation/word order. The scanner maps evidence
back to original source coordinates. The exact implementation and settings are
bundled in telltale_runtime/ and telltale.json. Word evidence is mean subword-token
class 1 softmax, averaged across overlapping windows. Softmax is computed in float64
on CPU after BF16-computed logits. Default model batch size is 8.

**Batch/padding sensitivity is known.** The later 492-document backend audit found
88 score differences greater than 1e-5 and 52 changed highlight sets compared with
older saved batches, with no headline changes in that audit. Controlled probes
reproduced old scores using the original 8-window batches. Exact replay must preserve
precision, batching, padding and hardware/runtime; the unchanged cutoff is not
portable numerical calibration. Synthetic export parity checks compare identical
execution geometry and do not claim cross-batch or cross-device equivalence.

## Training data and procedure

Human membership comes from fixed-human-1000-v1 and the separate
mixed-human-600-v1.1 expansion, across fiction, essays/reviews/memoir/personal
narrative, journalism/reportage, expository prose, poetry and correspondence.
Original source families include BNC, OANC, Gutenberg, Blog Authorship Corpus,
Public Domain Review and individually licensed hosted writing. References,
coordinates, transformations and hashes are retained; **no human source text,
full mixed examples or source-bearing prompts are included in this model bundle**.
The original humans are 825 postwar/175 prewar; expansion 400 postwar/200 prewar.
Those are collection totals, not a claim that every member entered training.

Independent generated works were requested as complete works without word-count
or AI-style instructions and then excerpted. Mixed material uses append/prepend/
infill requests around human anchors. Six current requested generator IDs:
`gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna`, `claude-opus-5-5`,
`claude-sonnet-5-5`, `claude-haiku-5-5`. Exact saved requested IDs plus their
paired responses establish request provenance; provider-returned IDs are retained
when available. Older generators in the original freeze are historical diagnostics,
not an implicit expansion of the current six-model training roster.

C uses 16,144 admitted windows: 8,322 mixed from 4,896 cases and 7,822 pure replay/control
windows. 504 unresolved copying candidates are quarantined from training. Split
membership is inherited by author/work/leakage group and generated siblings.
Human/AI token origins share half the total loss each; mixed/pure pools likewise.
Longer samples or extra sibling windows do not receive extra group mass.
Three epochs, seed 42, microbatch 2/effective batch 32, AdamW weight decay 0.01,
encoder LR 1e-5 and token-head LR 2e-5; all windows visited each epoch.

Epoch selection and cutoff selection used development only: primary human prose/
correspondence flags constrained to zero observed, mixed human-character spill no
worse than matched B, and precision-weighted character F0.5 selection. Poetry is
retained/trained/reported but secondary for epoch selection. Epoch1 was selected.
Zero flags on 238 supported nonpoetry development humans is not a population
false-positive guarantee. Internal/source-challenge data have already been opened.

## Recorded diagnostic results

These are retrospective results at the retained cutoff on previously opened
populations, not fresh blind confirmation or a comparison to a commercial detector.
Counts include supported AI only in detection denominators; unsupported documents
are listed separately. Document detection means any above-cutoff evidence, not that
most of a passage is highlighted. Controls are grouped samples, not IID people.

| Panel | Documents | Scored | Unsupported | Human false flags / scored humans | AI detected / scored AI |
| --- | ---: | ---: | ---: | ---: | ---: |
| conditional_isolated | 3240 | 2254 | 986 | 0/0 | 2041/2254 |
| human_control | 540 | 540 | 0 | 10/540 | 0/0 |
| mixed | 3240 | 3240 | 0 | 0/0 | 2513/3240 |
| original | 1985 | 1970 | 15 | 4/294 | 1675/1676 |

Across wholly human diagnostic panels: 14/834 flags (1.68%); nonpoetry 8/699 (1.14%),
poetry 6/135 (4.44%). These are observed rates on these groups, not a universal
false-flag rate. On the primary nonpoetry clear-copy mixed subset, highlighted
AI-character precision is 99.88%, recall 41.40%, and human-character spill 0.0289%.
High character precision does not mean complete AI-span recovery or accurate
semantic boundary identification. Original full-AI detection is 1675/1676 (99.94%);
conditional isolated-AI detection is 2041/2254 (90.55%), with 986 unsupported.
The complete evaluation.json gives exact per-generator/genre/panel denominators
and separately identified unresolved-copy diagnostics. Do not pool those cases
into copying-cleared span claims. This release adds no new detector evaluation.

## Intended use and limits

Research, education, exploratory writing diagnostics and comparing revisions.
Do not use the model for formal authorship determinations or decisions about people
or their work, including grading, discipline, misconduct proceedings, literary
authentication, publication acceptance or employment assessment.
The corpus is limited, largely postwar English with historical poetry/letters,
and genre/source/pretraining overlap may affect results. New models, paraphrases,
translation, editing and adversarial writing are not comprehensively validated.
Short spans and poetry are weaker. Raw cutoff changes are inference policy changes,
not retraining, and require separate evaluation. Mech-interp/feature explanations,
ensembling and calibrated authorship percentages are not implemented here.

## License, attribution and source boundaries

MIT for Telltale's original code/head contributions and model release.
The pinned base model declares MIT. LICENSE preserves Telltale's notice;
LICENSE-ETTIN.txt preserves the linked upstream JHU-CLSP notice, with exact provenance
in ettin-license-source.json. Runtime libraries retain their own licenses.
This does not relicense third-party human corpora, provider material or papers.
Source bodies are not distributed. A synthetic-text dataset is a separate release
with its own provenance/copying review, not a file hidden in this model archive.

Base model: https://huggingface.co/jhu-clsp/ettin-encoder-400m
Ettin paper: https://arxiv.org/abs/2507.11412
Upstream source: https://github.com/JHU-CLSP/ettin-encoder-vs-decoder

## Verification and release provenance

export-manifest.json lists weights/tokenizer/runtime/card/evaluation hashes, exact
source checkpoint identity, model parameter count and source commit. parity.json
records exact tensor equality, tokenizer identity and synthetic same-geometry
logit/word/document/highlight comparisons. No private text or training examples
are used in this check. The original checkpoint is retained unchanged.
