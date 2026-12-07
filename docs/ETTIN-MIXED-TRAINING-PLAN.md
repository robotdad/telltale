# Telltale: Ettin mixed training plan

**Latest execution:** the user authorized C after the saved-score cutoff comparison, with poetry monitored as a secondary category. C is running from B's encoder using the frozen 16,144 windows. [ETTIN-C-EXECUTION.md](ETTIN-C-EXECUTION.md) is the prospective C protocol and supersedes the older raw-0.5/all-genre C gate below. It uses development-selected prose-primary and all-human secondary operating points, unchanged training weights and direct mixed-token supervision. No further stage follows automatically.

Recorded 6 December 2026. **A/B and Gemma comparisons are complete; C is now explicitly authorized and running under the linked C protocol.** Remaining Gemma 500-word windows were skipped. Completed older results remain intact. This document records the original staged plan, informed by the measured transfer gap (retained study record; outside this distribution) and research review (retained study record; outside this distribution). Completed execution and results are in the A/B record (retained study record; outside this distribution); current mixed-token execution is in the C record (retained study record; outside this distribution).

The final admitted-data record (retained study record; outside this distribution) supersedes the availability estimates below: A has 4,056 passages; B has 7,373; C has 16,144 windows from admitted mixed cases and pure controls/replay. It quarantines 504 unresolved overlap candidates, with no split exclusions. Applied research insights (retained study record; outside this distribution) map each methodological choice to the evidence. The later explicit training instruction authorizes implementation/execution of A and B only.

A/B are now complete. The saved-score operating-point study (retained study record; outside this distribution) selects cutoffs from development humans and compares them on opened diagnostics: both conservative candidates observe 3/834 human flags, with B detecting 32.7% mixed documents versus A's 16.6%, and 71.0% isolated conditional AI versus 25.1%. Original AI detection is 81.1% for B versus 99.3% for A. These results support recommending C as the next distinct experiment; C has not started. Before fitting it, explicitly amend its prospective operating-point selection rule rather than treating the earlier raw-0.5/spill gate as passed. No highlights were recomputed from saved aggregate document scores.

## Objective and fixed decisions

Improve detection of continuations, preceding passages and infills while protecting human writing. Separately learn where evidence occurs inside a mixed document. The original retained detectors remain available and unchanged.

- Backbone/tokenizer: `jhu-clsp/ettin-encoder-400m`, revision `7662476d60abb071a5bd319c9f3074f3072c062d`.
- Primary context: nominal 200 words, sentence-aligned 180-220, using existing `encoder-layout-v2` normalization and original-coordinate mapping. Natural whole poems/letters remain an explicit separate condition. No 500-/1,000-word training arms in this plan.
- Cutoff stays 0.5. No threshold search, fitted score combiner, probability calibrator, LLM judge or new generation.
- Six primary generators only: `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`. Historical generator records remain available for diagnostic testing, not these new fits.
- Reuse all original freezes, selected generation attempts, exact prompts, raw responses and source coordinates. No relabeling/removal based on a detector score.

## Available training inputs

These are train-split availability counts before cross-collection group checks, copying adjudication and exact canonical-word measurement. They are not a claim that an optimization-ready manifest already exists.

| Input | Available | Treatment |
| --- | ---: | --- |
| Original human roots | 500 | Existing nominal-200 views or natural whole forms |
| Fresh human anchors | 300 | 50 per genre; pure-human input and source-matched all-human controls |
| Original generated training units from the six current models | 3,256 | Every admitted ID remains in each relevant epoch, using its nominal-200 view or whole natural form |
| Selected conditional cases | 5,400 | 300 anchors x 3 conditions x 6 generators; one selected nonempty response per case |
| Conditional prose returns with at least 180 recorded AI words | 1,921 | One nominal-200 isolated window for passage adaptation; exact canonical count checked in preflight |
| Conditional natural poems/letters | 1,800 | Whole returned work for passage adaptation, including short returns |
| Conditional prose returns below 180 recorded AI words | 1,679 | No invented/padded isolated-200 input; use them in mixed localization windows |

The 5,400 training cases include 4,597 assembled-length-eligible cases, 800 retained short forms and three terminal empty-response statuses with earlier nonempty poetry returns (8, 25 and 23 words). Use those earlier saved nonempty returns as prescribed by the existing selection rule; no API replay. Length eligibility describes the assembled document, not the isolated AI span. Before copying/group filters, Arm B therefore has up to 3,721 conditional passage examples plus 3,256 original generated examples and 800 human roots: 7,777 examples. This is a root/example inventory, not a claim that they are independent authors.

Original generated training membership by exact model: `claude-haiku-5-5` 560; `gpt-6.1-terra` 557; `gpt-6.2-sol` 549; `claude-sonnet-5-5` 543; `gpt-6-luna` 530; `claude-opus-5-5` 517. Original human training genres: fiction 150, essays/memoir 100, journalism 120, expository 50, poetry 35, correspondence 45. These original allocations are not changed.

## Sequence and comparison arms

| Step | Run/arm | What is fitted | Question answered |
| --- | --- | --- | --- |
| 0 | `ettin-mixed-v3-preflight` | Nothing | Are identities, source groups, provenance, labels, spans and usable counts correct? |
| 1 | `encoder-ettin-mixed-v3-original-control` (A) | Fresh pinned pretrained encoder + binary passage head; original current-generator training units and both human pools | What does a matched six-generator baseline achieve with the fresh human controls? |
| 2 | `encoder-ettin-mixed-v3-conditional` (B) | Same fresh pinned pretrained encoder/head initialization as A; add isolated conditional AI | Does conditional-writing exposure repair the transfer gap? |
| 3 | `encoder-ettin-mixed-v3-localizer` (C) | Start from B's development-selected encoder; add a token classification head and continue fitting | Can direct span supervision improve localization while protecting human spans? |
| 4 | Frozen report | Nothing | Compare A/B/C with the existing 200- and 500-trained retained Ettin baselines and completed 200-window Gemma results |

A and B start from the same pretrained backbone and seeded head, rather than from the retained nine-generator detector. This makes their difference a data ablation and prevents new primary fits from inheriting supervised historical-generator exposure. Original retained models remain the historical baseline, not an overwritten checkpoint. C is a separately versioned model; it does not replace B automatically. If B fails the human-error gate, report that outcome and do not automatically launch C; review the plan before adding that training expense.

## Step 0: create and freeze the training manifest

1. Verify both human freezes, the original generated freeze, role configuration, saved attempt-selection rule, text/response hashes, source reconstruction and normalization identity. Read saved local/private files; Git receives IDs/counts/hashes/offsets, never human text.
2. Reuse the completed CPU provenance/copying audit. Join flags using the selected response hash, model ID, run and custom ID, not just the case name. No pending check or unresolved overlap candidate enters the primary training loss. Clear candidates under the existing copying rubric; quarantine unresolved candidates and confirmed copied wording from hard AI-authorship supervision. Report response-origin and wording-origin separately. No paid reviewer calls are implied. No new generation fills these exclusions.
3. Join original and expanded author/work/source leakage identities across all partitions. Keep every source component, shared brief/topic, retry, generator sibling and length view in one partition. Quarantine conflicting training rows rather than silently changing either freeze. Check exact canonical duplicates across partitions. Report any conflict and its excluded IDs; do not invent extra diversity quotas or reopen collection.
4. Build all derived inputs deterministically with exact normalized/original/UTF-16 offsets. Preserve the actual window words, canonical hash, parent/case/source group, generator ID, condition, response origin, copying disposition, span truth and planned purpose. No source names, model IDs or boundary sentinels enter model text.
5. Freeze the metadata-only usage manifest, private-input hashes, role/config/code hashes and eligibility counts by genre/model/condition. Report the final admitted counts before training. The availability counts above are upper bounds until this gate passes. A conflict is a preflight result, not permission to resplit or collect replacement text.

The CPU preflight, A/B trainer, group-aware weighting/exposure and API-based evaluation are implemented. The detached A/B job is running. The new token-localization trainer/adapter remains unimplemented and unauthorized; preflight materialization of its inputs does not launch it.

## A/B passage examples, exposure and weighting

For original human/generated units, use their retained nominal-200 view or complete natural form. For each admitted new prose response with 180+ canonical words, take the first sentence-aligned nominal-200 window using the existing scanner; do not maximize over detector scores. Use whole returned poems/letters. For fresh human passage input use each saved anchor once. Keep short prose for C, not unsupported inputs labelled as successful negatives in A/B.

Every admitted original/current generated unit and eligible conditional case is visited once per epoch; this is not a subsample of a few hundred AI rows. Do not replace all-unit exposure with stochastic replacement sampling. Use a deterministic grouped shuffle that interleaves source/anchor and generator siblings, with seed `42 + epoch`.

Use weighted cross-entropy. Give human and generated classes 50% of total epoch loss each. Within each class give six genres equal total weight. For B's generated loss, give original and conditional cohorts half each, then split within each cohort by genre and exact model. Within a conditional model/genre, split weight equally over represented conditions, then source groups, anchors and admitted cases. Original generated rows split within model/genre over topic/assignment groups then units. Human weight is shared equally between original and fresh pools, then genre, leakage component and root. If a stratum is empty, report it and renormalize over represented strata; do not fabricate samples. Normalize final row weights to mean one over that arm's training manifest.

This uses every admitted row while stopping long-source/repeated-anchor siblings and the larger generated count from dominating the loss. A uses the same human rows and weights as B and the same original-generated within-cohort weights; only the conditional cohort is absent. Publish actual weight totals and sibling exposure by group.

## C localization examples and targets

Use every admitted selected training case, including short AI prose. Derive up to three distinct nominal-200 windows per case, without model-score selection:

- One window centered on each human/AI transition (one for append/prepend, two for infill), shifted within the document to stay within its actual words.
- One AI-interior window centered inside the generated span when a pure nominal-200 window exists. Deduplicate identical coordinates; do not pad short spans with invented text.
- For a natural poem/letter document below the minimum, retain one whole-short window with its actual length and provenance labels. Unsupported short prose remains an explicit exclusion rather than being silently truncated or padded.

Assign labels from exact construction ancestry: human tokens 0, new generated tokens 1. Separators, special tokens and tokens overlapping an ambiguous boundary receive ignored loss. At tokenizer offsets, check every mapping through Unicode normalization and word boundaries. Never label every token in a mixed window as AI. Supervise both boundaries and AI interiors; writing can be generated even where its style does not trigger a strong detector signal.

Add pure human controls from the original training pool and all-human counterparts for each new anchor/condition (up to 900 source-matched controls), plus pure AI inputs from B. Originals remain immutable. Their extracted windows have uniform origin labels. Group/deduplicate these controls before assigning loss weights; do not count the same all-human control once per six generators as six independent texts.

Use a new linear two-class token head. C's objective is per-token cross-entropy with equal total human/AI token weight and equal total loss between mixed-derived and pure-control/example pools. Within pools use equal genre weight, then equal represented generator/condition and source/anchor group weight. Divide each root's weight across its windows and nonignored tokens, so long works and extra boundary windows do not gain extra influence. Visit every admitted input window once per epoch. No new document-level binary label is propagated onto human tokens.

At inference, average subword evidence within each original word, then average that word's scores across covering windows; highlight words at 0.5 and derive the document flag from the maximum word evidence. This needs a new token-aware adapter and versioned output semantics. Existing A/B passage heads retain the current overlapping-window aggregation. Both expose uncalibrated evidence, not a percent probability of AI authorship. Ground-truth origin spans and evidence-driving features remain different concepts.

## Optimization and stopping

| Setting | A and B | C |
| --- | --- | --- |
| Encoder initialization | Pinned pretrained Ettin, same seed/head initialization | B's selected encoder; new token head, seed 42 |
| Trainable parameters | Encoder and passage head | Encoder and token head |
| Epoch cap | 3 each | 3 |
| Optimizer | AdamW, weight decay 0.01 | Same |
| Learning rate | 2e-5 | Encoder 1e-5; token head 2e-5 |
| Microbatch/effective batch | 2 / 32 | 2 / 32 |
| Precision/attention | Float32 parameters/optimizer; BF16 autocast; SDPA | Same |
| Gradient clip | 1.0 | 1.0 |
| Random seed | 42 | 42 |
| Context handling | No truncation; fail preflight if tokenizer input exceeds 7,999 tokens | Same |

No development hyperparameter search. Save every epoch, model/tokenizer identities, optimizer/RNG state, complete predictions, config/manifest/implementation hashes and a small save/reload parity receipt. One GPU job at a time on the established DGX Spark runtime; no software/model-tree moves, new setup or multi-Spark training. A change to these settings after results needs a successor amendment, not an undocumented retry.

## Selection, human-error gate and evaluation

Use only the existing development partitions to select epochs. They contain 100 original human roots plus 60 fresh anchors; the latter yield up to 180 all-human condition controls. The development pure-human document panel is therefore up to 280 documents from 160 roots, with exact admitted/supported counts recorded before evaluation. Never treat repeated controls as independent authors. Leave calibration partitions unused in this fixed-cutoff experiment.

For each epoch, run the same fixed 200-word scanner and score:

1. Pure-human document false flags, by original/fresh pool, genre, source and actual length.
2. Isolated AI detection, separating original work excerpts, conditional prose and natural-short forms, by exact generator ID/genre/condition.
3. Mixed-document AI presence, AI-character precision/recall, human-character false highlights, transition displacement and actual AI-span-length bands. Unsupported inputs remain explicit.

**Candidate gate:** zero false flags on the admitted pure-human development panel at 0.5, and mixed human-character false-highlight fraction no greater than the retained 500-trained Ettin at 200-word windows on the identical development documents. Among passing epochs choose highest mean macro-genre AI recall over three equally weighted supported cohorts (original AI, isolated conditional AI, mixed presence); tie-break by fewer human-character highlights, then earliest epoch. Report missing strata and keep natural-short metrics separate. If no epoch passes, retain the original detector as default and report the unsuccessful experiment; do not lower the gate or tune the cutoff. B proceeds to C only if a passing B epoch also improves conditional macro-genre recall versus the retained conservative baseline; otherwise pause for review. Retention on original AI is reported alongside the transfer gain, not hidden in one pooled accuracy score.

The current original and mixed internal/source-challenge tests have been inspected. Use them after freezing a candidate as diagnostic/regression comparisons, never as fresh blind evidence or a source of training examples. Report all error IDs, unsupported cases, group counts and 2,000 source-group bootstrap intervals. Keep all versions visible even if none improves the human-error tradeoff. A credible final claim for a chosen successor requires a separately reserved, untouched confirmation set; this plan does not authorize collecting it.

## Cost, deliverables and order of operations

The previous 200-word Ettin arm took about 286-289 seconds per epoch over 5,409 training examples on DGX Spark. Availability before filters gives A up to 4,056 passage examples and B up to 7,777. C has at most 16,200 mixed windows plus pure replay/control windows; actual counts are recorded by preflight. These differ in token lengths and evaluation cost, so linear scaling is only an initial estimate.

Allow roughly 10-20 minutes of training for A, 20-35 for B, and 40-90 for C if its gate passes. Budget approximately **2-4 hours overall including tokenization, repeated development scans, checkpoint verification and reporting**, excluding manual copying adjudication or unresolved provenance work. This is an estimate, not a launch promise; record measured tokens/second and completion estimate after the first epoch. The detached runner can finish and write results without assistant polling. Do not run it concurrently with the active Gemma job.

Execution order after plan review: finish the authorized 200-word Gemma baseline; implement and test manifest/label/weight handling; run CPU preflight and publish exact admitted counts; implement/train A and B only with training authorization; evaluate the fixed B gate; train C only if the recorded authorization and gate permit it; freeze and report the comparison. Registry additions use new run IDs. Private text, checkpoints and optimizer state remain on private research storage; Git receives this plan, machine-readable recipe, usage manifests, metrics and error IDs.

The original [planning recipe](../configs/ettin-mixed-v3-plan.json) remains unchanged because the preflight pins its hash. Its earlier `execution_authorized: false` is historical planning evidence, not the current A/B execution record. The separately frozen A/B launch configuration (retained study record; outside this distribution) records the user's new authorization, `authorized_arms: [A, B]`, and `localization_authorized: false`. Even if B passes its gate, stop and show human false flags and AI detection by exact generator/genre before any localization work.

## Fixed cutoff decision and unattended execution

The user delegated the cutoff decision. Keep raw **0.5** for all A/B development and diagnostic scoring: the controlled question is whether training exposure improves conditional transfer at the same decision rule. Do not choose a new threshold from opened tests or compensate for a failed human-error gate. A larger score is uncalibrated evidence, not measured authorship probability. If no epoch passes, retain the current conservative detector as default and report the best diagnostic epoch separately. Any future operational threshold study uses an explicit successor protocol and reserved calibration data; none runs here.

Development selection uses all pure-human controls and only unambiguous, completed-copy-check positive cases. Mixed human-highlight restraint is measured against the retained 500-trained Ettin on those identical eligible development cases. Unresolved copying cases remain in separately labelled diagnostic evaluation. The frozen launch index records this before fitting.

The detached runner waits for both complete Gemma 200-window metrics before any CUDA/model import, then serializes A and B. It saves each epoch's weights, latest optimizer/RNG state per arm, metadata predictions/errors, selected epoch and generic-backend save/reload parity. It does not overwrite retained models. A metadata-only Windows collector checks every five minutes and commits its owned result paths on completion/failure. An hourly completion follow-up in this chat reports results or failure and then disables itself. No assistant polling loop is required.
