---
language: en
license: mit
library_name: transformers
pipeline_tag: token-classification
base_model: jhu-clsp/ettin-encoder-400m
tags:
- ai-text-detection
- research
---
<img src="./telltale.png" width="180" alt="Telltale">

# Telltale v1.1

An experimental English-writing detector with document evidence scores and text
highlights. This is the expanded ordinary-control model, epoch 3, with the locked
cutoff **0.9998977001452742**. It succeeds Telltale v1.0; both remain available.

**Research and education only.** Training and evaluation used limited data. Do
not use this tool for grading, discipline, misconduct decisions, literary
provenance, employment or other formal judgments about people or their writing.

Contemporary magazine articles and business correspondence can produce long false
highlights; compression-style AI edits are detected less often than with v1.0.
Scores and highlighted coverage measure model evidence, not authorship
probabilities or percent AI authorship. The evaluation is limited in scope.

[Source and app](https://github.com/robotdad/telltale) ·
[Install and run](https://github.com/robotdad/telltale/blob/main/docs/QUICKSTART.md) ·
[Versions and results](https://github.com/robotdad/telltale/blob/main/docs/MODEL-VERSIONS.md) ·
[Previous model](https://huggingface.co/robotdad/telltale-ettin-400m-v1)

## Model and operating point

Ettin encoder, approximately 395M parameters, with a direct linear two-class
word/subword evidence head. It was trained on human, generated and mixed English
writing; this release is the second expanded ordinary-control run, epoch 3.
External EditLens/Human Detectors data was used only for evaluation, not training,
and is not included. Private human texts and mixed documents are not distributed.

The source checkpoint SHA-256 is
24fdb6433d6776b5634788f8f7022488c018dcfa4a6e7ad121a5e42d49eaf846.
The base revision is 7662476d60abb071a5bd319c9f3074f3072c062d.
Model ID: encoder-ettin-expanded-control-epoch-3. Label 0 is HUMAN; label 1 is AI.

The standalone bundle includes safe-format FP32 weights, tokenizer, configuration,
inference code, exact cutoff, checksums, numeric evaluation and synthetic export
parity. Default document analysis uses overlapping 200-word prose windows,
NFKC/whitespace normalization, averaged token/word evidence and maximum covered-word
evidence for the any-evidence flag. Short unsupported inputs are not human verdicts.

## Use and resources

Follow the source project's quickstart to download an immutable snapshot and start
the local app/API. No provider keys, corpus acquisition or training is required.
The custom architecture and bundled runtime are executable code: use the reviewed
release and verify its manifest. Keep the tokenizer, config, runtime and cutoff
with the weights; a weights file alone does not define the detector.

Qualified on NVIDIA DGX Spark / GB10, 128 GB unified memory, Linux and CUDA BF16
forward with FP32 parameters and CPU float64 softmax. The download is about 1.58 GB.
6–8 GB GPU memory and 16 GB system RAM are unvalidated planning estimates; other
hardware/precision choices require qualification. Padding, batching and cache
context can affect evidence. Exact parity applies to the recorded execution
geometry, not arbitrary hardware or batching.

See evaluation.json for named populations and support denominators. Some AI/mixed
results are previously inspected diagnostic subsets; unsupported inputs are kept
separate. Blog-selected cutoff confirmation is not an all-genre guarantee.

## License

MIT for Telltale original contributions, with the upstream Ettin MIT notice in
LICENSE-ETTIN.txt. This does not redistribute or relicense the human source corpus.
