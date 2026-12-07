# Telltale document detector backend

The backend/API/UI audit (retained study record; outside this distribution) records
492 documents, the implemented engineering fixes, Reality Check evidence and
inference choices held for judgement. Responses now echo resolved
`analysis_settings`; this separates saved model defaults from per-request settings.
Token-adapter replacement clears failed state, and Gemma's feature cache supports
serialized requests from successive HTTP threads. Readiness separately reports
`adapter_initialized` and actual `model_load_verified` residency. The audit found
batch-sensitive scores/highlights; no inference policy or cutoff was changed.

The [Telltale frontend](DETECTOR-FRONTEND.md) is served by this same loopback API.
It adds optional `evidence_cutoffs` keyed by requested model ID; these overrides
affect only the current request's aggregation, never registry or raw-score caches.
Unknown/nonfinite cutoffs are rejected before inference. Arbitrary `threshold`
fields remain invalid. `/ready` reports current model state separately from
`/health`. The server supports exact allowed browser origins for the final
Frontdoor proxy; it does not provide its own user authentication.

## Configurable document classification

The optional `document_policy` request object adds a coverage-based document label
independently for every executed model. It does not change evidence cutoffs,
highlights, cascade triggers, `flagged` or combination rules. Those continue to
mean **any evidence above the checkpoint's cutoff**. No serving registry or model
is promoted by this extension.

```json
{
  "text": "Document supplied by caller",
  "model_ids": ["encoder-ettin-mixed-v3-c-epoch-1"],
  "document_policy": {
    "ai_minimum_fraction": 0.8,
    "human_minimum_unhighlighted_fraction": 0.9
  }
}
```

Use an explicitly configured registry containing that checkpoint. Omitting
`document_policy` or setting it to null disables the label; `{}` explicitly opts
into the 80%/90% preset. Thresholds are inclusive: label AI when highlighted
characters reach 80%; otherwise Human when unhighlighted characters reach 90%;
otherwise Mixed. The two regions must not overlap. Invalid, unknown or nonfinite
settings fail before inference. No new defaults were selected on test outcomes.

Each result includes `document_classification`: `label`, resolved `policy`,
`any_ai_evidence`, `ai_highlight_fraction`, `unhighlighted_fraction`, character
counts, coverage and `complete`. Fractions count original Unicode codepoints in
the union of scored-window intervals, including internal whitespace. Overlapping
windows/highlights count once; leading/trailing whitespace is excluded from the
analyzable envelope. Unsupported, empty or incompletely covered documents get
no label. This applies to scalar window adapters and token evidence alike;
window-adapter highlights remain coarse regional evidence.

**Human is a policy label, not proof of human authorship.** Unhighlighted text is
not established human. Fractions are measured highlight coverage, not calibrated
authorship probabilities. This is inspired by Pangram's document aggregation,
but our binary conservative evidence is not equivalent to its three provenance
classes. Keep the underlying fractions and any-evidence flag visible to callers.

Changing this policy reuses cached model scores when a score cache is supplied.
Existing response summaries can also be relabeled with the pure Python function
`classify_fraction(highlighted_characters, analyzed_characters, policy, complete)`
from `prose_detector.backend.document_policy`, without any model or source text.

The reproducible `backend replay-document-policy` command applies the same
implementation to retained highlights and hash-verified private fixtures. The
80%/90% C replay (retained study record; outside this distribution)
contains fixed-policy diagnostic results, with genre, exact generator ID and split
breakdowns in `summary.json`. Only metadata is exported; fixtures stay private.

## C token-evidence extension

The C experiment adds registry `output_type: token_evidence` and optional per-checkpoint `cutoff`. Its adapter returns a score for each canonical word (mean of subword scores), and overlapping windows average each word's estimates. Highlights retain original Unicode/UTF-16 offsets. Window `score` is maximum word evidence for this adapter; `mean_word_score` and `maximum_word_score` are explicit. Document score is maximum covered-word evidence. Scalar passage adapters keep the existing aggregation, and registry entries without a cutoff retain 0.5. Request-level arbitrary threshold injection is still rejected.

Token score caches bind checkpoint/implementation/input identity and exclude only the cutoff, allowing true re-thresholding of highlights without another forward pass. Tokens/word-score vectors stay private in this experiment; exported results carry metadata and original-coordinate highlights. These scores are uncalibrated and the highlights are provenance evidence, not explanations of linguistic causes. The [C execution protocol](ETTIN-C-EXECUTION.md) defines development-only prose-primary selection and secondary all-human/poetry reporting. No global serving registry is replaced by the C launch.

The backend is a script-callable Python API with a thin loopback HTTP transport.
One versioned registry describes any number of adapters and retained checkpoint
versions. Model execution, window aggregation and cross-model decision policy are
separate. The initial comparison runs four checkpoint versions independently;
no ensemble or cascade result is used as the experiment verdict.

## Retained registry

| Model version ID | Backbone | Retained head |
| --- | --- | --- |
| encoder-ettin-layout-v2-head-500 | jhu-clsp/ettin-encoder-400m @ 7662476d60abb071a5bd319c9f3074f3072c062d | best-500.pt |
| encoder-ettin-layout-v2-head-200 | jhu-clsp/ettin-encoder-400m @ 7662476d60abb071a5bd319c9f3074f3072c062d | best-200.pt |
| gemma-layout-v2-head-500 | google/gemma-4-26B-A4B @ 24548b62aa021d562695c04aaf7758a1ea47990b | frozen-head-500.pt |
| gemma-layout-v2-head-200 | google/gemma-4-26B-A4B @ 24548b62aa021d562695c04aaf7758a1ea47990b | frozen-head-200.pt |

configs/detector_registry.json pins checkpoint hashes and adapter source hashes.
A new baseline receives a new ID/revision; results retain both model identity and
its complete registry-entry hash. An adapter factory implements predict(texts)
and close(). The registry is not limited to two models or neural architectures.
The current scanner requires encoder-layout-v2; a different input policy needs
an explicitly implemented successor policy. Existing checkpoints were trained on
the original nine-generator population; their membership is not retroactively
changed by the current six-generator role policy. No fitting runs here.

## Calling the backend

On the qualified DGX Spark runtime, with the checkout available on PYTHONPATH:

    python -m prose_detector.backend.cli models --registry registry.json
    python -m prose_detector.backend.cli analyze --registry registry.json --input request.json --output result.json --cache scores.sqlite
    python -m prose_detector.backend.cli serve --registry registry.json --cache scores.sqlite --host 127.0.0.1 --port 8087

The repository's common entry point also exposes backend api and backend benchmark.
The Windows checkout does not contain the retained GPU weights; registry artifact
paths refer to the established DGX Spark experiments. No model download is performed.

HTTP exposes GET /health, GET /v1/models and POST /v1/analyze. Requests/responses
are UTF-8 JSON. The server binds only to loopback. There is no human-facing app or
persistent public service. The HTTP handler calls the same function as scripts.

Single/independent request:

    {"text":"Document supplied by caller", "model_ids":["encoder-ettin-layout-v2-head-500"], "window_words":200, "policy":{"mode":"single"}}

Any number of model_ids can be requested with mode independent. Results stay
separate; combine defaults to none. Optional combine all or any produces a
consensus flag only when every requested model produced a supported result.
It never averages uncalibrated model scores into a claimed probability.

An arbitrary-length cascade uses ordered steps:

    {"text":"Document supplied by caller", "policy":{"mode":"cascade","steps":[{"model_id":"encoder-ettin-layout-v2-head-500"},{"model_id":"gemma-layout-v2-head-500","when":{"model_id":"encoder-ettin-layout-v2-head-500","minimum_score":0.5}}]}}

A trigger references an earlier model and supports minimum_score, maximum_score
and flagged. A skipped or unsupported earlier result does not satisfy a trigger.
All executed results and skipped-step reasons are returned. IDs and policy fields
are checked before inference; unknown request fields are errors rather than
silently ignored settings. The existing decision cutoff remains 0.5.

## Scores, highlights and offsets

The primary window target is 200 words (180-220 band), with 500 words (450-550)
as a comparison. Stride defaults to half the target. Prefer sentence or verse-line
boundaries; record word-boundary fallback and final tail coverage explicitly.
Short prose returns unsupported_length. Experiments explicitly enable whole_short
for short poems/letters, identically for human and generated controls; those results
are distinguishable from nominal-length windows.

Inputs use exactly the retained encoder-layout-v2 canonicalization: NFKC,
whitespace collapse and standalone ATX marker removal. Punctuation remains.
The original input is never rewritten. Scores map through canonical words to
original character intervals, including Unicode normalization expansions.
Coordinates are half-open Unicode codepoint offsets, with UTF-16 offsets alongside
for browser clients. Input and canonical hashes, input-policy/protocol version,
actual word counts, window/head identity and coverage remain in the response.

Average scores of all windows covering each word. Highlight evidence >=0.5 and
merge adjacent flagged words without crossing an unflagged word or omitted markup.
The document detector score is the maximum covered-word average. Long-document
human false flags must be measured because maximum aggregation can amplify them.
Return every window score and the highlights; include per-word scores on request.
These are regional window evidence, not causal word attribution. probability_ai
is null pending validation/calibration. Highlighted coverage is not the fraction
actually authored by AI. Empty/unsupported inputs never receive a human verdict.

## Compute and caching

Analysis calls serialize model execution. One adapter is resident at a time.
Score cache keys bind the registry identity and canonical window hash. Gemma
features additionally bind pinned backbone revision, pooling and input policy;
retained heads can reuse identical vectors without rerunning the backbone.
Context overflow fails explicitly; no silent tokenizer truncation. Responses do
not echo submitted text. Private fixtures and numerical feature caches stay in
ignored research directories; Git receives metadata, scripts and diagnostics.

## Initial evaluation

The frozen fixture plan is data/experiments/document-backend-v1/protocol.json.
It contains development, internal-test and source-challenge splits only, inherited
from mixed-human-600-v1.1: 4,319 mixed documents, 4,319 corresponding pure-AI spans
and 720 pure-human controls. One entirely empty Luna case cannot make a positive
fixture and is recorded explicitly. Human controls reconstruct each original
condition, use the same join layout and are deduplicated across generator models.
All source-component groups remain within their inherited split.

The 18-document development pilot has paired human/mixed/pure-AI controls across
six genres, all six generators and three conditions. It selects by hashes, never
by detector outcome. First qualify each adapter on 32 exact old locked inputs
against retained predictions. Fail on a decision flip or maximum score difference
>=0.01. Then run the pilot and full fixtures through the same API, independently
for four checkpoints at both window targets. No calibration or policy selection
uses reserved test results. CPU backend tests also exercise HTTP transport.

Reports retain supported/unsupported counts, document human false flags and AI
recall, labelled-character localization, genre/condition/generator/split/AI-span
length slices, timings and error IDs. Document counts are correlated within source
components, whose counts are also reported. Zero observed flags is not zero
population risk. Copying flags remain diagnostic until adjudicated; pending or
candidate overlap populations must not be described as a verified clean corpus.
The user's latest explicit build-and-test instruction authorizes diagnostic
scoring; it does not authorize retraining or a clean-copying claim.

The user explicitly approved the private fixture transfer and full comparison.
The archive and every entry were verified on DGX Spark; the experiment directory is
0700 and private text files are 0600. The background runner performs the approved
mixed pilot and then all eight full comparison cells. The metadata-only collector
updates data/experiments/document-backend-v1/mixed-run/REPORT.md and commits its
owned metrics/error-ID files locally on completion. It never downloads source
fixtures or raw prediction bodies. The earlier rejected upload remains recorded
as history; explicit user approval superseded that transfer block. No corpus is
published or added to Git.

## Collecting results

    python -m prose_detector backend collect-results --watch --commit-on-complete

The Windows helper scripts/windows/start-document-collector.ps1 starts this light
metadata collector independently. It uses no LLM calls or GPU. Three consecutive
SSH collection errors stop it for review while the remote inference continues.
Completion commits only its owned result paths, preserving unrelated staged work.
