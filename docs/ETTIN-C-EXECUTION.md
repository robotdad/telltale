# Telltale: Ettin C execution protocol

Authorized and launched 6 December 2026. This is the first fit using actual mixed passages with per-token human/AI ancestry supervision. Earlier B was isolated conditional-AI adaptation. The live C record (retained study record; outside this distribution) and frozen run configuration (retained study record; outside this distribution) define this execution; older raw-0.5 C gates in the original proposal are superseded by the prospective selection rule below.

## Fixed data and training

- Start from the encoder in `encoder-ettin-mixed-v3-b-epoch-2`, checkpoint SHA256 `0691bcd109128604ba2dceb21ac82f708a6f635f5dd1a3824e7c202e438c701b`. Discard the binary passage head and attach a new two-class linear token head.
- Keep all 16,144 preflight-admitted windows: 8,322 mixed windows from 4,896 cases, plus 7,822 distinct pure human/AI replay/control inputs. The 504 unresolved copying candidates remain quarantined; original freezes, selected responses and source text do not change.
- Keep all six genres and the exact preflight loss weights. Human and AI token origins each carry half the total loss; mixed and pure pools each carry half. Source/anchor siblings and longer windows do not gain extra mass. Every admitted window is visited once per epoch using the seeded group-interleaved shuffle.
- Three epochs, seed 42, microbatch 2/effective batch 32, AdamW decay 0.01, gradient clip 1, encoder learning rate 1e-5 and token-head learning rate 2e-5. Float32 parameters/optimizer with BF16 autocast and SDPA in the existing DGX Spark runtime.
- All special/ambiguous boundary/padding tokens have ignored labels and zero loss. A fixed global mean active-token count normalizes accumulated loss, so batch length does not silently change the preflight loss mass. Runtime token IDs must exactly match the CPU preflight.
- Nominal 200-word overlapping windows, existing NFKC/layout-neutral input policy and original Unicode/UTF-16 coordinates. Natural short poetry/correspondence remains explicit; unsupported short prose is not counted as a clean negative.

## User priority: poetry stays visible and secondary

The user made poetry the least important category while asking that we continue to watch it. Training data and weights therefore stay unchanged, while **primary epoch selection concerns the five nonpoetry genres** (including correspondence). Poetry remains in full diagnostics and has its own metrics. Its errors are never pooled away or silently discarded.

## Prospective operating-point and epoch selection

For each epoch, score development only and freeze two tie-preserving cutoffs:

1. **Primary prose-zero:** lowest cutoff with zero observed nonpoetry development human document flags (238 supported humans in the existing panel).
2. **Secondary all-human-zero:** lowest cutoff with zero observed flags across all 278 supported development human controls, including 40 poetry controls.

Raw 0.5 development results are retained as a reference. A/B cutoffs are not inherited by the new head. No diagnostic score chooses a cutoff or an epoch. These are empirical development budgets, not guarantees of zero population false positives.

Before C fitting, re-evaluate B on the identical development inputs at its own nonpoetry-zero cutoff. This supplies a compatible mixed-human-character-spill budget, replacing the earlier comparison to B's raw-0.5 highlights. Thus a C epoch is eligible only when its primary cutoff is usable, it flags zero supported nonpoetry human controls, detects some AI characters and has no greater human-character spill on clear-copy mixed development cases than B at the same operating-point rule.

Among eligible epochs choose the highest macro AI-character **F0.5** across the five nonpoetry clear-copy mixed-development genres; tie-break by lower mixed human-character spill and earlier epoch. F0.5 emphasizes precision over recall. If none is eligible, retain the best diagnostic epoch and explicitly report that result; do not retune against opened diagnostics, run more epochs or promote a model automatically. Retain original/pure replay and report complete-work recall to expose regressions.

## Evidence, highlights and boundaries

Each word receives the mean of its subword token probabilities; words covered by multiple windows receive the mean of that word's estimates. The document score is the maximum covered-word evidence. Highlight only contiguous words above the selected cutoff, using the original source coordinates. This replaces passage-score smearing for C. It is evidence localization, not a causal explanation of which linguistic feature looks generated.

Convert BF16-computed logits to float64 probabilities on CPU to avoid gratuitous float32 saturation near 1; scores remain uncalibrated. Store exact cutoff precision. Word-score vectors remain in a private checkpoint-bound SQLite cache so later cutoffs can genuinely recompute highlights without rerunning the encoder. The generic detector API now supports registered `output_type: token_evidence` models and per-checkpoint cutoffs. Existing registry entries without a cutoff keep their previous 0.5 behavior. No global/default registry is replaced.

Report document human false flags and AI detection by exact generator/genre/panel, character precision/recall/F0.5, human false-highlight fraction and construction-boundary metrics. A boundary match uses a fixed 20-word tolerance. Conditional nearest-boundary distance is accompanied by missed/spurious boundary counts; no-prediction cases are not credited with perfect alignment. Report primary and all-human operating points separately and keep copying candidates labelled. Source-group bootstrap intervals accompany document metrics. The internal/source-challenge data are already opened diagnostics, not fresh blind confirmation.

## Execution and retention

The private 0700 DGX Spark root is `$EXPERIMENT_ROOT/ettin-mixed-v3-c`; extracted files are 0600. The hash-bound bundle includes C inputs and the minimal versioned implementation. No environment/model-tree setup or movement, new generation, paid judge or external sample upload occurs. A/B are complete; C is the only job this launch starts.

Save each epoch's weights and latest optimizer/RNG state, selected operating points, exact checkpoint identity, backend word-score parity, predictions, highlight/error IDs and metrics. Private source bodies, token IDs/labels, models and score caches stay on private research storage. Git receives metadata only. The five-minute collector rejects source-text/token fields recursively, updates the live report and commits only its owned result paths when terminal. The hourly completion heartbeat reports completion/failure and deletes itself. No assistant polling loop is used, and no further training/deployment follows automatically.

Initial validation: 32 targeted tests passed, including mixed word evidence, subword averaging, source/UTF-16 mapping behavior, cache reuse across cutoffs, poetry-secondary selection and collector privacy. Remote compile/CLI checks passed; token preflight and baseline finished; launch verification observed epoch 1 advancing at about 5.4k tokens/second. Estimated training is roughly 40-90 minutes plus evaluation/reporting; actual rates and timings are recorded by the job.
