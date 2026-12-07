# Telltale roadmap

## 7 December frontend and interpretation amendment

C and the private DGX Spark frontend are implemented. The latest operational status is
[DEPLOYMENT.md](DEPLOYMENT.md); older stage/status tables below are historical.
The frontend now leads with the existing any-evidence judgement **AI detected** or
**No AI detected**, followed by coverage/highlights. Unsupported and incomplete
inputs remain explicit; optional coverage categories are secondary. This changes
presentation, not cutoffs or the trained model.

The detector presentation comparison and deferred interpretation plan (retained study record; outside this distribution)
records Pangram, GPTZero and Copyleaks output semantics. It also records the
user-reported Opus5.5 Claude-app case (11.2% highlighted,25 fragments) as a future
mechanistic-interpretation/context-sensitivity diagnostic. Highlights are contextual
provenance predictions, not established causal explanations. No interpretation
experiment, third-party submission or new training is authorized by this record.

Latest execution amendment, 6 December: finish both retained Gemma heads at **200-word inference windows only**; skip remaining Gemma 500-word runs and preserve completed Ettin results. The [concrete Ettin mixed-example training plan](ETTIN-MIXED-TRAINING-PLAN.md) defines a current-generator original-data control, isolated conditional adaptation and a separately gated span-localization arm. It is written for review; no successor training has started. This amendment supersedes the broader eight-cell inference schedule below.

Updated 6 December 2026. The user authorized the extensible backend and independent inference comparison. The current API contract and execution gates are in [DETECTOR-BACKEND.md](DETECTOR-BACKEND.md). The user has now authorized reusable acquisition and conditional mixed-text tooling, with expanded local human sources; the current plan is [MIXED-COLLECTION-PLAN.md](MIXED-COLLECTION-PLAN.md). The purpose is to support experiments that improve generated writing, with particular attention to human false flags and to retaining examples the detector misses.

## Current sequence

| Stage | Deliverable | State |
| --- | --- | --- |
| Frozen human and generated collections | Hash-bound IDs, provenance and length views | Complete |
| CPU controls | Length, format and lexical references | Complete |
| Ettin full fine-tuning and calibration | Three retained checkpoints and fixed calibration maps | Complete |
| Locked Ettin evaluation | Internal and challenge 3 Ã— 3 length matrices, genre/source/model errors, both saved-calibration and original-0.5 decisions | Complete; results (retained study record; outside this distribution) |
| Document scoring and highlights | Registry-backed Python/HTTP API, window scores and original-offset highlights | Backend implemented; adapter qualification and independent comparisons in progress |
| Mixed-text validation | Expanded local sources, conditional API generation, exact origin spans and controls | All six generators collected; copying audit finishing; inference fixtures frozen with diagnostic overlap labels |
| Gemma comparison | Frozen heads retained; score the same documents alongside Ettin | Pure-text locked comparison complete; mixed fixtures await the reviewed generation pilot |
| Gemma LoRA | Adapt attention and compare against frozen heads | Fit verified; substantive fitting deferred pending the comparison |
| Inkling 2 Mini | Pin a checkpoint, qualify final-loop features, train heads, then consider adapters | Proposed architecture comparison |
| Provider transfer and human learning curves | Separate provider-held-out fits and nested human-size study | Planned additional training |

Gemma completed the same nine normalized-input cells in 59.3 minutes. At matched 500 words it flagged 0/300 humans and 2,481/2,486 generated units (99.80%). The complete results (retained study record; outside this distribution) retain genre, model and length breakdowns at the unchanged 0.5 cutoff. This is the frozen-feature-head comparison, not LoRA fitting.

## Locked-test checkpoint

Ettin scored all nine train/test length combinations in 13.1 minutes. At matched length and the original 0.5 cutoff, internal/challenge human flags were 4/7 at 200 words, 0/1 at 500 and 0/4 at 1,000, each out of 150 humans. AI recall stayed at least 99.92%, 99.83% and 100% respectively. The saved calibrated cutoffs flagged 16/30, 24/51 and 13/35 humans at those matched lengths while detecting every generated sample. Preserve both results and cutoffs. This shows the calibration operating rule transferred poorly to these reserved human populations.

## Agreed operating rule and first implementation

On 6 December the user selected the original 0.5 cutoff and requested this written plan before implementation. Use the retained classifiers' original two-class softmax scores. Keep the earlier calibrated maps and results as historical experimental evidence. The document prototype uses the same normalization for both classes and both backbones.

Use 200-word windows as the primary path and 500-word windows as comparison. Run retained 200- and 500-word-trained heads independently for Ettin and Gemma. The existing 0.5 cutoff is unchanged. The current mixed fixtures and exact backend contract are frozen under data/experiments/document-backend-v1/. No combination policy is used as the primary comparison verdict.

For prose, make contiguous sentence-aligned windows within the 180-220 or 450-550 word bands, advancing by about half the nominal word count. Retain the final eligible window to cover the tail. If a short input cannot supply a primary 500-word window, route to the 200-word head explicitly. Inputs without an eligible prose window receive an unsupported-length result. Whole poems and letters retain their natural form; short works can receive a whole-work score, while localization on short natural forms is reported separately. Long verse windows follow complete lines. Preserve exact original character coordinates through normalization, with invariance checks for whitespace rewrapping and Unicode compatibility normalization.

Return a structured record containing model revision, input-policy version, original text hash, window/head choice, raw scores, original offsets, highlighted spans and summary measurements. Keep original text in private artifacts. The tracked run records contain hashes, IDs, coordinates and metrics. Provide a local HTML review view showing the original document, highlights and a plain score legend.

For each original word average the scores of all windows covering it. Highlight words with a mean score of at least 0.5 and merge adjacent highlighted spans without crossing intervening unhighlighted words. Set the document detector score to the maximum covered-word mean, and flag the document when this score is at least 0.5. Keep per-window evidence available for inspection. Report the fraction of scored words highlighted and the fraction of the original document covered by eligible windows. Unscored portions remain visibly unscored. Sentence and line summaries average their covered-word scores.

Label the overall number as a detector score. Highlighted coverage measures the detector's response. A calibrated probability of AI presence and an estimated true AI-authored fraction are later, separately validated outputs. This stage fits no new aggregator or cutoff. Retain the exact 0.5 rule and measure its document-level false-positive behavior, including the effect of more windows in longer documents.

## Implementation deliverables and execution order

1. Freeze a versioned configuration and fixture index before scoring. Bind all scripts, checkpoints, input policies, parent IDs and composition settings to hashes.
2. Implement the common normalized-text/original-offset mapper, deterministic window selection and model wrappers. Check identity of canonical input under rewrapping, correct offsets through Unicode expansion, tail coverage, empty/unsupported inputs, natural forms and reproducible save/reload.
3. Produce the seeded pure and mixed fixtures below, without using model scores for parent selection or composition. Freeze origins and exact boundaries before any scan.
4. Run the complete Ettin scanner over the development fixtures, then the reserved internal and challenge fixtures with the same rule. Engineering fixes get a recorded version and reason. Keep every scoring outcome and error ID.
5. Run Gemma's retained frozen heads through the same scanner and fixture index. Pin its tokenizer and classifier state. Compare scores, human document flags, localization, missed generated spans, runtime and memory. Use cached representations only when the exact window hash, backbone, tokenizer and input policy match.
6. Save JSON metrics, per-window predictions, document decisions, highlight offsets and source-component grouped uncertainty. Write the model-by-window/genre/fraction comparison in the repository and retain full local examples of human false highlights and AI misses.
7. Review whether either detector needs token/sentence supervision or Gemma adapter fitting. A change to document scoring, cutoff, training data or architecture gets a successor run. No new threshold is selected from the opened mixture tests.

## Current mixed-text collection

[MIXED-COLLECTION-PLAN.md](MIXED-COLLECTION-PLAN.md) replaces the earlier proposed splice-only pilot. Search upstream sources, including the established Gutenberg pool, acquire additional originals locally, then derive every train/dev/test extract from saved local sources. Keep the original 1,000-human freeze unchanged. The proposed expansion is 600 new human units across the same six genres, with a majority postwar.

Reusable tools now cover inventory, discovery, intake receipts, reviewed anchor compilation, exact conditional prompts, batch submission/polling, reconciled direct fallback and origin-labelled assembly. Append, prepend and infill create coherent new model text around saved human anchors. The proposed first pilot uses 12 anchors and two existing models, at most 72 requests. No paid mixed requests have run. CoAuthor is excluded; mechanistic interpretation is deferred.

After source review and collection, freeze the controls and exact human/AI boundaries before scoring. Report document recall and human false flags, character-level localization, boundary displacement, copying diagnostics and sensitivity to formatting, by genre, generated fraction and length. Every derivative inherits its parent groups and split. Preserve short and imperfect responses as outcomes.

The app may later try a recorded typography recheck only on flagged inputs, retaining both scores. Validate this on controls before treating a score flip as evidence. Blanket punctuation cleaning and automatic human verdicts from flips are not established detector behavior.

## Parallel Gemma and Inkling work

Gemma's retained frozen-head classifiers score the same fixtures at the original 0.5 cutoff without further backbone fitting. Compare document human errors, localization and latency directly with Ettin. Reuse its passage feature cache where IDs match; new overlapping windows need new forward passes. Run the logical comparison tracks alongside one another and serialize large GPU jobs on DGX Spark until memory and contention are measured. Full LoRA remains a separate multi-epoch expense.

Inkling 2 Mini is an autoregressive looped MoE. Its 24 stored layers produce 48 layer applications because its middle 12 layers run three times with shared weights. The official card reports about 20 GB mixed-precision weights and supports inference on one DGX Spark. That hardware statement covers inference. Repeated computation adds work even with shared parameters. [Official model card](https://huggingface.co/thinkingmachines/Inkling-2-Mini)

For the Inkling comparison pin one checkpoint and training-compatible precision, verify text-only hidden-state access, and pool the final token after the final loop pass. First cache representations and fit the same weighted heads, calibrate and score the same held-out populations. Measure speed and memory before adapting attention. Any adapter through the recurrent block must be shared across repeated applications, and gradient and save/reload tests must cover those passes. The dataset, offset mapping and evaluation code transfer; Gemma's features and tokenizer do not. More computation and different pretraining may help, but detection and highlighting gains require measurement.

## Provisional work budget

| Work | Planning estimate | Basis |
| --- | --- | --- |
| Locked Ettin scoring and aggregation | 15–30 minutes scoring, plus reporting | Inference from retained checkpoints |
| Scanner and offset mapping | About one implementation day | Engineering estimate including invariance checks |
| Conditional mixed collection and provenance checks | Measure after source intake and API pilot | Acquisition/review plus provider latency; see collection plan |
| Ettin mixture scoring, aggregation and reports | Tens of minutes to a few hours of compute | Depends on window count and document lengths |
| Parallel frozen-Gemma scoring | Several hours of compute | Prior feature extraction took 123 minutes for the passage study; new window volume differs |
| Inkling qualification and first feature comparison | One setup/qualification session, then measured budget | Runtime compatibility and final-loop feature access are still unverified |

These are planning estimates, not measured timings for the document scanner. The next implementation is mainly engineering and inference. Adapter fitting, edited-text acquisition and additional architecture experiments add separate work.

## DGX Spark capacity and scheduling

Read-only snapshot at 12:30 PST on 6 December 2026: one GB10, 121 GiB total memory, 115 GiB available, GPU utilization 0%, power 4.12 W and 1.7 TiB free disk. The completed detector processes were absent. The 563 MiB occupied swap is a snapshot of existing allocation, not evidence of current paging activity.

CPU fixture construction, windowing, rendering and aggregation can proceed while a GPU job runs. Ettin's retained checkpoint is about 1.5 GB on disk; its full inference memory is larger and will be measured with the actual window batch. Gemma's measured BF16 text-backbone allocation was about 47.1 GiB, and its longest-input adapter backward fit check peaked at 63.7 GiB. Frozen inference has no backward activations but still holds the backbone. Both models can drive the GB10 heavily during batches, so GPU utilization can approach full even when memory use fits.

Run Ettin and Gemma as parallel project tracks with a shared scoring queue, scheduling GPU jobs consecutively on DGX Spark. Let document construction and reports overlap GPU scoring. Record useful windows/second, wall time, peak allocation and available system memory for each model. Estimate full scoring time from a 100-window warm benchmark. The earlier 13-minute Ettin locked test and 123-minute Gemma reference run are sizing anchors, not scanner throughput measurements.

Wait to launch Inkling training until this document comparison is recorded. Its official 20 GB download is quantized inference storage, not its training footprint. Gemma plus Inkling adaptation could consume most unified memory and compete for the same GB10 compute and bandwidth. Aggregate active parameters do not predict that peak. We can prepare an Inkling environment, pin a candidate revision and inspect its final-loop feature API alongside CPU work; loading it or training adapters needs an isolated qualification and measured resource budget. A second Spark could host that work under its own machine authorization, with transfer and shared storage costs recorded.
