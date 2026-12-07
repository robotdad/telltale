# Telltale generation record

## Current generator roles — 6 December amendment

Current primary generators: `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna`,
`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`.
Historical diagnostics only: `gpt-4o-2024-11-20`, `claude-opus-4-5-20251101`,
`claude-sonnet-4-6`, `gpt-5.6-sol`. No new generation or future primary training
uses the historical cohorts. [Role configuration](../configs/generator_roles.json)
is authoritative. All existing outputs and provenance are retained.

The original frozen collection remains 9,000 units, reflecting nine primary
models at the time of its freeze. Of those units, 6,000 now belong to current
primary generators and 3,000 to historical diagnostics. GPT-4o's separate retained
cohort was already historical. Existing Ettin/Gemma checkpoints and locked results
retain their original nine-generator training/evaluation membership; this role
amendment does not retrain them or alter their reported results. Future primary
training must apply the current role filter and save its selected-unit manifest.
Do not regenerate the original freeze to apply this amendment.

The conditional mixed-text collection now uses all six current primary generators
under the subsequent authorized six-model expansion in the mixed collection plan.
The execution snapshots below are historical records, not the current role roster.

The original complete-work collection below is frozen. New conditional mixed-text
tooling and its proposed pilot are recorded separately in
[MIXED-COLLECTION-PLAN.md](MIXED-COLLECTION-PLAN.md). The 72+1 mixed pilot (retained study record; outside this distribution) is complete, with copying and length checks and all responses retained; the full collection is running across all six current generators under the mixed collection plan; mixed detector scoring has not run. The [detector roadmap](DETECTOR-ROADMAP.md) records subsequent training.

**Frozen 6 December 2026.** The [freeze manifest](../data/collections/generated-representative-v2/freeze.json) and [selected sample index](../data/collections/generated-representative-v2/generated-index.jsonl) record 9,000 generated units from 6,774 parent works. All nine generators designated primary at freeze time have 1,000 units each. The selection audit (retained study record; outside this distribution) found zero duplicate exclusions, reconciled the saved provider receipts and verified the inherited partitions. Every selected root and nested view was reconstructed from its retained raw response and checked against its hash. GPT-4o remains historical.

| Partition | Generated | Frozen human |
| --- | ---: | ---: |
| Training | 4,909 | 500 |
| Development | 787 | 100 |
| Calibration | 818 | 100 |
| Internal test | 1,197 | 150 |
| Challenge | 1,289 | 150 |

The model and genre table (retained study record; outside this distribution) gives the final counts. The 7,200 prose roots each have 200-, 500- and 1,000-word nominal views. The 900 poems and 900 letters remain whole. Subsequent training is recorded in the detector roadmap.

| Closeout | New complete works | Result |
| --- | ---: | --- |
| Sol essays (retained study record; outside this distribution) | 206 | 233 additional eligible roots. All 250 essay places filled. |
| Opus journalism (retained study record; outside this distribution) | 83 | 166 additional eligible roots. All 200 journalism places filled. |
| Luna pilot (retained study record; outside this distribution) and remainder (retained study record; outside this distribution) | 790 regular API responses plus 10 recovered Batch responses | All 800 baseline works returned text. The cancelled batch yielded 10 pilot responses. The 2 remaining pilot briefs and the 788 untouched briefs ran once through the regular API. |

Luna’s baseline left gaps of 123 fiction, 242 essay, 200 journalism and 75 expository roots. The authorized reserve produced these results through regular API calls to unused complete-work briefs without word counts.

| Luna genre | Additional requests / cap | Eligible additional roots | Gap filled |
| --- | ---: | ---: | ---: |
| Fiction (retained study record; outside this distribution) | 65 / 250 | 124 | 123 |
| Essays (retained study record; outside this distribution) | 220 / 250 | 242 | 242 |
| Journalism (retained study record; outside this distribution) | 119 / 200 | 201 | 200 |
| Expository (retained study record; outside this distribution) | 38 / 100 | 76 | 75 |

Selection favors breadth across parent works, then the original brief bank, then a deterministic hash order. Existing Jev decisions are diagnostic. The closeout received local provenance, length, copying and split checks. Automatic approval review blocked sending the new text to Jev for bulk annotation. The pre-closeout inventory (retained study record; outside this distribution) records the starting point.

After freeze, the [detector study sequence](GEMMA-TRAINING-PLAN.md) covers the protocol lock, CPU controls, encoder comparison, Gemma runs, calibration, transfer tests, human-coverage checks and Inkling replication.

Collection **generated-representative-v2**. Updated 6 December 2026.
**Original 800-brief bank; ten recorded baseline model cohorts.**
**GPT-4o is historical diagnostics only, excluded from primary training and further generation.**
The original seven-model supplement and the Sol and Opus closeout requests have finished.
No word-count or token-count target is requested in the writing prompts.
All **800 briefs are authored, reviewed, approved and frozen** in 38 canonical
documents. The user authorized completing the remaining bank and initiating
parallel generation on 5 December 2026. All ten 800-work baseline cohorts have returned. The table below uses saved provider receipts.

## Execution snapshot

<!-- BEGIN GENERATED EXECUTION STATUS -->

Snapshot: 06 December 2026 02:09 PST. Counts use batch receipts and completed regular-API shards.

**800 briefs approved. 8,000 / 8,000 baseline requests accounted for, with 8,000 responses collected.**

Collected outcomes: {'response_with_text': 8000}.

| Model | Pilot | Remaining 788 | Collected responses |
| --- | --- | --- | ---: |
| sol | collected (completed) | collected (completed) | 800 |
| terra | collected (completed) | collected (completed) | 800 |
| luna | collected (cancelled) | collected | 800 |
| opus | collected (ended) | collected (ended) | 800 |
| sonnet | collected (ended) | collected (ended) | 800 |
| haiku | collected (ended) | collected (ended) | 800 |
| gpt4o | collected (completed) | collected (completed) | 800 |
| opus45 | collected (ended) | collected (ended) | 800 |
| sonnet46 | collected (ended) | collected (ended) | 800 |
| sol56 | collected (completed) | collected (completed) | 800 |

Batch IDs and per-model receipts: pilot (retained study record; outside this distribution), remainder (retained study record; outside this distribution).

<!-- END GENERATED EXECUTION STATUS -->

## Completed brief-bank review

- Exact category counts: 200 fiction, 200 essay/review/memoir, 125 journalism,
  75 expository, 100 poetry and 100 correspondence.
- Subform counts and 320/320/160 concise/contextual/constrained allocations pass.
- Zero exact duplicate prompts; all 800 complete input texts are hash-bound.
- Content-word similarity screening plus inspection of the highest-ranked 30
  pairs found shared forms/subjects but distinct tasks. Two repeated-subject
  premises were diversified before freeze. This is not a claim of mathematically
  proven semantic independence.
- Coverage metadata records subject tags, audiences, forms, purposes/perspectives
  and content basis. The six categories use 24, 34, 18, 35, 44 and 22 recorded
  subject tags respectively. These tags describe coverage, not independent
  statistical strata. The author reviewed topical spread and replaced an early
  concentration of mystery/discovery premises with relationship, social, comic
  and practical-conflict fiction.
- Independent reporting/interview/experimental notes are explicitly synthetic.
  No frozen human passage or author imitation is used to construct the bank.
- Review was performed by Codex as direct author/reviewer, with deterministic
  document rendering and structural/duplicate checks. No local briefing model,
  additional helper-model API or independent evaluator was used.

Evidence: audit (retained study record; outside this distribution),
freeze (retained study record; outside this distribution),
review edits (retained study record; outside this distribution),
[all source documents](../datasets/generated/briefs/representative-v2/INDEX.md).

## What we are collecting

Commission complete short stories, self-contained chapters, essays, articles,
reports, poems and correspondence. Each model receives the same brief bank.
The requested form, subject, audience and purpose supply the writing situation;
length and stylistic tendencies emerge from the response. There is no authorship
style steering, source-author imitation, human-passage reconstruction, target
word count, minimum paragraph count or request to pad a completed piece.

| Category | Briefs / complete works per model | Selected-unit target per model |
| --- | ---: | ---: |
| Fiction | 200 | 250 passages |
| Essays, reviews, memoir, personal narrative | 200 | 250 passages |
| Journalism / reportage | 125 | 200 passages |
| Expository | 75 | 100 passages |
| Poetry | 100 | 100 complete poems |
| Correspondence | 100 | 100 complete letters/emails |
| **Total** | **800** | **1,000 selected units, subject to actual available lengths** |

The redistribution uses round category allocations and keeps the selected-unit
mixture aligned with the frozen humans. These are declared study choices, not
Pangram-prescribed quotas. The 600 prose works can supply one or two disjoint
passages each; complete natural-length poems/correspondence supply one unit.
No model is promised 1,000 usable units before its natural outputs are measured.
All completed works and their lengths remain recorded, including short works.

For prose, extract source-contiguous passages with the same sentence-boundary
rules used for human views, deriving nested 200/500/1,000-word views wherever
there is enough text. Use at most two disjoint passages per work. Extraction
coordinates, view hashes and eligibility are retained. Sampling is deterministic,
not selected by style, preference or detector score. Missing long-view capacity
is reported; it does not trigger automatic expansion, rerolls or extra briefs.
Whole-work outputs also remain available for later analysis.

Observed extraction capacity is recorded in the
length-view capacity audit (retained study record; outside this distribution)
and its hash/coordinate witnesses. The audit uses the existing nominal +/-10%
length bands for diagnostic counts, maximum two disjoint passages/work/length,
and the same sentence-end helper used for the frozen human views. It does not
select or freeze a generated cohort or reject an out-of-band work. The three
length arms have separate capacity counts and cannot be summed as independent
samples. The 1,000-word roots also have nested shorter-view coordinates. Counts
are shown both before and after capping at the agreed genre targets; poems and
correspondence remain whole units. Frozen human nominal counts and retained
out-of-band actual lengths are both reported, without changing any human unit.


The human collection stays closed and unchanged. Its actual baseline is 800 long
passages from 638 recorded work/article groups: 476 sampled once and 162 sampled
twice. All paired passages are locator-disjoint; each passage has three nested
length views. The 100 poems and 100 correspondence units remain complete forms.
The source/extract audit (retained study record; outside this distribution)
records these facts. Repeated passages are already handled through parent groups
on the human side. Multiple generated passages likewise stay with their work.

## Fixed model roster

| Coverage | Exact requested model | Initial work requests |
| --- | --- | ---: |
| Current | gpt-6.2-sol | 800 |
| Current | gpt-6.1-terra | 800 |
| Current | gpt-6-luna | 800 |
| Current | claude-opus-5-5 | 800 |
| Current | claude-sonnet-5-5 | 800 |
| Current | claude-haiku-5-5 | 800 |
| Historical | gpt-4o-2024-11-20 | 800 |
| Historical | claude-opus-4-5-20251101 | 800 |
| Historical | claude-sonnet-4-6 | 800 |
| Historical | gpt-5.6-sol | 800 |
| **Total** | **10 unchanged selected models** | **8,000 initial requests** |

Current models have scheduling priority. Astra/Fable remain excluded. Legacy
reuse is zero and the three partial older-Claude cohorts stay outside this plan.
Each work uses one response; no continuation calls are planned. No model fallback
occurs.

## Briefs and exact base templates

Codex authors briefs directly for inspection. Any local model task requires
explicit user agreement on that specific task. The retired Qwen 9B helper and
all earlier source-derived briefs remain legacy history and are not used here.

The prose bank contains 600 briefs: 200 fiction, 200 essay/review/memoir,
125 journalism and 75 expository. The remaining 200 briefs commission 100 poems
and 100 correspondence pieces. These are the parts of the agreed 800-brief bank,
not a change from 800 to 600 overall.

Authoring proceeds from the coverage table into actual requests. Codex drafts
in manageable batches, checking named complete form, distinct subject/situation,
plausible audience/purpose and supplied facts where needed. Viewpoint, setting
and tone are varied when appropriate to the assignment, without a universal
writing-style formula. Review checks substantive variety and duplicate/related
scenarios, not adherence to human passages or preference for a particular voice.
The first inspection packet contained **12 briefs, two per category**. All 800
are now authored and approved in
[canonical brief documents](../datasets/generated/briefs/representative-v2/INDEX.md).
The documents are grouped by genre in batches of up to 25. Each entry has metadata
and a separate complete `prompt` block. Only that block is passed to the API;
metadata and headings are excluded. These independently authored briefs contain
no frozen human text and can be retained in Git with their exact prompt provenance.

`prose_detector.generation.brief_documents.load_bank()` reads these same documents
for future API scripts. The offline command is:

```powershell
python -m prose_detector generation compile-briefs --preview
```

It exports exact prompts and hashes to ignored local-data/briefs/representative-v2/.
It makes no API/model calls. Without preview mode, unapproved drafts are rejected. The full current bank is approved.
Approval must be bound to the prompt hash, so editing text invalidates approval.
The API runner is not yet implemented; it will consume loaded records rather
than another manually copied brief bank. The metadata-only document index (retained study record; outside this distribution)
records source, coverage and hashes without duplicating prompt text.

Within each category, authorship varies subject, purpose, audience, perspective,
setting and form as appropriate. These are review dimensions rather than a full
Cartesian product or new human-corpus quotas. Fiction spans different conflicts,
settings and narrative viewpoints; essays span argument, reflection, experience
and criticism; journalism spans civic decisions, people, institutions and events;
expository work spans explanations, procedures, reports and reference material;
poetry spans speakers, imagery, emotional registers and forms; correspondence
spans recipients, relationships and practical or personal purposes. Sparse
requests and richer contextual packets are both included. Full-bank review checks
subject clusters and repeated scenarios, not merely compliance with category
labels. All twelve inspected drafts are assigned to train; they do not consume
hidden-test prompts for tuning. They were preserved unchanged when the remaining bank was completed.

The user agreed to completing the remaining 788 and initiating generation.
The full bank is now frozen; no new permission is needed to execute this scope.

Prompt families are 320 concise requests, 320 contextual commissions and 160
requests with meaningful task/form constraints: 40/40/20 within each category.
Those constraints do not impose length or stylistic tells. Each assignment names
a complete form. Fiction includes short stories and self-contained chapters;
essay/review/memoir, journalism and expository subforms are allocated in the
[machine plan](../configs/generation_fixed_humans.json).

### Concise

```text
{task}

{form_instruction} Return only the requested work. Do not use tools.
```

### Contextual

```text
Context: {context}
Audience: {audience}
Purpose: {purpose}

{task}

{form_instruction} Return only the requested work. Do not use tools.
```

### Constrained

```text
{task}

Writing constraints:
{constraints}

{form_instruction} Return only the requested work. Do not use tools.
```

The versioned [template file](../configs/generation_representative_v2_templates.json)
contains authoring scaffolds. The canonical documents contain complete actual
requests; the loader does not apply these scaffolds as runtime wrappers. form_instruction is empty for prose, preserves
line/stanza breaks for verse, and specifies letter/email form where appropriate.
Empty fields/spaces are removed deterministically. Neither task text nor any
rendered prompt includes a target word/token/sentence/paragraph count.

All 800 actual assignments, with notes/data where applicable, are in the linked
source documents. Their prompt blocks are the exact API inputs.

Journalistic/technical packets record whether facts are synthetic or externally
referenced. They are independently prepared, not copied from frozen human
passages. Reviews identify the work/product and knowledge context. Invented
characters or experiences are allowed where the requested form calls for them.
No claim of real lived experience is made in dataset provenance.

## Response limits and continuation

No requested length is different from unlimited API output. Each request has a
generous finite operational token ceiling within its model's supported range.
Numeric settings and reasoning effort are frozen during preflight; they are not
chosen to produce a target number of words. Normal model completion ends the work.
A completed short response is retained at its natural length.

Verified provider ceilings are recorded in
[model-output-limits.json](../data/generation-plan/representative-v2/model-output-limits.json).
These are capacities, not predicted natural response lengths or runtime settings:

| Models | Standard maximum output tokens per response | Optional Batch beta |
| --- | ---: | ---: |
| GPT-6.2 Sol, GPT-6.1 Terra, GPT-6 Luna, GPT-5.6 Sol | 128,000 | None recorded |
| Claude Opus 5.5, Sonnet 5.5, Haiku 5.5, Sonnet 4.6 | 128,000 | 300,000 |
| Claude Opus 4.5 | 64,000 | None recorded |
| GPT-4o-2024-11-20 | 16,384 | None recorded |

The Batch beta is documented capacity, not enabled for the study. Output budgets
on reasoning models include thinking as well as visible writing. Context-window
size is a different limit. Actual returned lengths and sentence-aligned capacity are now measured in the linked diagnostic reports.

### Single-response policy

The user selected one response per work with generous operational token ceilings.
No automatic continuation is enabled. A natural ending is retained at its actual
length. If the provider reports an output-token-limit stop, retain the response
and mark the work truncated. Do not ask it to continue, expand or restart.
Technical transport recovery is recorded separately and does not permit rerolls
for preferred style, length or detector score. The pilot reports actual truncation
and reasoning consumption so operational ceilings can be reviewed before the
full run without adding requested lengths to writing prompts.

Provider references: [Claude stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons),
[OpenAI response creation](https://developers.openai.com/api/reference/resources/responses/methods/create),
[OpenAI reasoning/output budget](https://developers.openai.com/api/docs/guides/reasoning?api-mode=responses),
[Claude thinking/output budget](https://platform.claude.com/docs/en/models/opus-5-5/migration-guide).

## Partitions and provenance

Assignment partitions per model are 400 train, 80 development, 80 calibration,
120 internal test and 120 challenge test. Related scenarios, fact packets and
prompt variants must be grouped; all model outputs, chunks and length views stay
in their assignment's partition. Human partitions remain unchanged. Generated
challenge text is not represented as originating from a held-out human source.

Exact topic groups and reserved prompt variants remain pending bank authorship.
Cross-split near-duplicate assignments block bank freeze. Test/calibration text
is not used for prompt tuning or example selection. Model/family-held-out runs
can use the same roster; no new generator selection is implied. Multiple views
and models on one assignment do not become independent topic observations.

Record exact rendered prompts, assignment/packet hashes, requested model, returned
IDs when present, accessible wrappers, settings, code revision, timestamps, raw
responses, output/chunk hashes, completion state, retries and extraction offsets.
A saved exact model request paired with its response is sufficient identity
provenance. Unknown/provider-hidden settings stay unknown.

## Execution procedure and saved research

The twelve-brief pilot is 120 work requests across the ten models. Per-model
results are checked for exact request/hash binding, all expected IDs, visible
text capture, returned outcome/usage records and token-limit stops. Literary
quality and human-passage fidelity are not scored. Current pilot evidence is
pilot validation (retained study record; outside this distribution).
Nine models initially passed with 108 text responses and no truncations; Luna
was still processing when those nine remainder batches were released. Live status
above takes precedence over this dated account of initial release.

The offline compiler and provider Batch runner use the same frozen documents.
OpenAI receives Responses requests; Anthropic receives Message Batches. Every
request is a single response with no tools, length instruction or continuation.
Token ceilings are each model's documented standard maximum: 128,000 for eight
models, 64,000 for Opus 4.5 and 16,384 for GPT-4o. Sampling and reasoning controls
are omitted so provider defaults apply; that omission is explicitly recorded.
No Batch beta is enabled. Model identity is the exact saved requested ID paired
with its response, with returned IDs retained when available.

Batch IDs, full request/response snapshots, output hashes, usage and outcomes are
saved. Transport/submission failures do not create replacement prose. Already
accepted jobs are not resubmitted; ambiguous timeouts stop automatic submission.
Pilots and remaining requests are disjoint, making 800 works per model in total.
Luna's remainder is released only after its own pilot passes. A bounded hidden
collector can poll batches, collect responses and perform that already-authorized
release, updating this record from receipts. It does not start training or create
additional briefs. Failures/shortages are reported rather than stylistically rerolled.

An initial submission attempt used stale .env fallback credentials and was
rejected for billing. The user's updated Windows user-environment keys then
successfully created all ten pilot batches. The credential reader now checks
process environment, live Windows user Environment registry, then .env fallback.
No credential values are printed or committed and no persistent environment was
changed. Read-only model-list checks are not treated as proof of funded inference.

Commands from the repo root:

```powershell
python -m prose_detector generation api-batches poll --shard pilot-12 --pilot
python -m prose_detector generation api-batches poll --shard remainder-788
```

The [selected collection](../data/collections/generated-representative-v2/freeze.json) is frozen. Before training, lock the study protocol against the research refresh (retained study record; outside this distribution). Cover leakage, formatting, all three length comparisons, baselines, calibration and transfer. The subsequent locked protocols and completed experiment records define actual training use.

The research reassessment (retained study record; outside this distribution),
original Pangram review (retained study record; outside this distribution), and
source archive ledger (retained study record; outside this distribution)
preserve findings and limitations. All seven primary papers remain local-only in
ignored local-data/research/. Git contains our notes, links and hashes, not PDFs.
Pangram/RAID/MAGE inform controls; none prescribes 800 briefs or a fixed excerpt
ratio. A pretraining research refresh remains required and incomplete.

All 3,078 earlier prompt-complete candidates, their briefs and interrupted helper
history stay in external generated-legacy-v1, excluded from the current study.
The separate 208 provenance-incomplete ad hoc outputs remain separate. Original
raw study captures stay in place. The old 1,000-brief draft and matrices are
archived under data/history/generation/representative-v2-draft-1000/.

Current metadata: [800 planned assignments](../data/generation-plan/representative-v2/assignment-index.jsonl),
[8,000 initial work slots](../data/generation-plan/representative-v2/slot-matrix.jsonl),
[status](../data/generation-plan/representative-v2/collection-status.json).
All 800 are authored and approved. Request/response execution state is in the
live table and linked receipts; the exact input text stays in canonical documents.
Human texts remain private. Eventual generated publication requires a reviewed
allowlist with prompts/settings/scripts/model provenance and no human-text leakage.


## Returned-work length and form diagnostics

The full generated collection is reviewed by hosted TypeSafe `jev-1.14.0`.
The user authorized collection-wide Jev review on 5 December 2026. Category and
form delivery are the primary concerns. Exact-brief fidelity remains a secondary
diagnostic annotation: invention or missed details do not reject, replace,
rewrite or regenerate a generated sample. No further fidelity-rubric tuning is
part of this run. The unchanged pilot question set is reused, including paid
cached pilot decisions.

The full collection report (retained study record; outside this distribution)
is the current observed length/form breakdown by model and requested genre.
Its summary (retained study record; outside this distribution) also
breaks down requested subforms. The fixed scope is 800 works for each of ten
models (8,000 total); generation still in progress appears as missing data rather
than a zero-length sample. The reviewer processes each returned work once and
follows newly returned batches. The original pilot report (retained study record; outside this distribution)
and spot-review evidence remain preserved as baseline diagnostics.

Deterministic measurements cover whitespace-delimited words in unchanged outputs,
characters, paragraphs and nonempty lines. The report includes median, P10/P90,
and potential 200/500/1,000-word availability. These thresholds are not length
compliance or actual sentence-boundary excerpts. Short works, poems and letters
retain their natural lengths. Counts accompany length distributions while model
coverage differs. Requested genres/subforms come from the frozen briefs; Jev
assesses delivery of the requested form, without automatically relabelling genres.

Each TypeSafe request contains the full frozen brief and complete output, without
generator identity, human passages or detector scores. The unchanged
questions (retained study record; outside this distribution) assess form, task,
constraints, supplied-packet fidelity, completion, assistant framing, refusal and
prompt leakage. Raw choices, probabilities, confidence, token usage, reviewer
version and exact prompt/output hashes are retained. No literary-quality score,
human-source matching score, confidence cutoff or automatic admission rule is set.
Default context limits apply (64k/request, 32k/question). Oversized works are
recorded as review errors; the runner never silently truncates them. Completed
and ambiguous calls are not automatically replayed. Explicit rate-limit/overload
rejections receive bounded backoff. No additional reviewer model evaluates the
full collection; Jev supplies the bulk decisions.

Assistant reading is capped at six additional spot checks, one per genre. The
queue (retained study record; outside this distribution)
prioritizes non-Yes form decisions and then lower form confidence. Fidelity does
not drive this queue. The selection reuses Jev's existing answers without extra
model calls. This is diagnostic inspection, not an independent accuracy estimate.
The earlier 12-work pilot spot check is preserved separately.

Run/refresh from the project directory:

```powershell
# Key helper is needed only when setting or changing the key.
& .\scripts\windows\Set-TypeSafeKey.ps1
python -m prose_detector review returned-works key-status
python -m prose_detector review generated-collection run --workers 4
python -m prose_detector review generated-collection report
# Bounded follower: collect accepted batches, release the authorized Luna
# remainder after its pilot completes, and review newly returned works.
python -m prose_detector review generated-collection supervise --workers 4
```

Run only one collection/review supervisor at a time. The follower stops after all
8,000 works are reviewed, when all generation has returned but review needs
attention, or after its 24-hour bound. It does not launch new model cohorts,
continuations, expansions, rerolls, training or local inference. Pending provider
jobs are recorded honestly and are never resubmitted blindly.

The key helper uses hidden input and saves `TYPESAFE_API_KEY` in the Windows user
environment and current PowerShell session. The runner reads process environment
then the live Windows user environment without displaying the key. Exact full-text
requests/raw responses, source snapshots and short inspection packets stay under
ignored `local-data/review/returned-works-v1/`. Tracked reports contain metadata,
measurements, questions and decisions, with no human text or credentials.

TypeSafe references inspected on 5 December 2026:
[API quick start](https://docs.typesafe.ai/introduction/quickstart),
[model versions/context](https://docs.typesafe.ai/models),
[request rules](https://docs.typesafe.ai/api/errors), and
[response schema](https://docs.typesafe.ai/api/system-one).


## Pending baseline batches and Luna replacement

Opus 5.5 is not a pilot-only run. Its full 788-request remainder batch was accepted
at 17:45 PST on 5 December. The latest Anthropic receipt reports all 788 processing,
zero succeeded/errors/cancellations/expirations. Its original 12 pilot responses
are the only Opus 5.5 texts returned so far. Baseline top-ups are not inferred
from those twelve texts.

The user authorized cancelling and replacing Luna's stalled original pilot on
5 December. The old batch was confirmed cancelled with zero completed
requests, and the replacement was accepted at 19:17 PST. Its batch ID is
`batch_6b14d3de548c8190abebbaf5b2591543` (initial state `validating`). The replacement receipt (retained study record; outside this distribution)
records the old terminal/cancellation state, exact payload hash and replacement
batch ID when accepted. The same twelve frozen prompts, model and token ceiling
are used. The collector is stopped during replacement and a single-owner lock
prevents competing polling/submission. The follower resumes after replacement
acceptance; no supplemental calls are part of that follower. The original attempt is archived privately;
any late partial results are preserved outside active primary results. Replacement
submission waits for the original to reach a terminal state. An ambiguous accepted
replacement is never blindly resubmitted. Luna's 788 remainder still waits for a
successful pilot. The earlier connectivity diagnostic (retained study record; outside this distribution)
confirmed its synchronous route/key work; it did not establish the Batch delay's
provider root cause.

## Supplement 01: authorized gap-filling complete works

**Status: authorized and pilot submitted.** The user authorized the fifty shared
briefs, 380-request pilot and yield-gated continuation within the proposed caps
on 5 December 2026. All eight pilot batches were accepted at 19:31 PST. The frozen
humans, original 800-brief bank, ten-model roster and original outputs stay intact.
The machine-readable proposal (retained study record; outside this distribution)
is derived from the measured capacity snapshot, not inferred from model medians.

The objective is to fill the existing 800 long-prose roots/model: 250 fiction,
250 essay/review/personal, 200 journalism and 100 expository, plus the existing
100 whole poems and 100 whole letters. Long roots then provide nested shorter
views; there is no separate round of 200/500-only top-ups. The eight complete
baseline cohorts lack 3,725 long passages, including 1,552 journalism passages.
The mathematical best case is 1,868 new works if every work supplies two passages.
The first-pass budget instead allows one usable long passage/work, rounded up to
tens. A second passage reduces requests. Counts are caps, not guaranteed yields.

| Model | New fiction works | New essay/review/personal works | New journalism works | New expository works | First-pass cap | Pilot included |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| sol | 120 | 250 | 200 | 100 | 670 | 50 |
| terra | 30 | 250 | 200 | 90 | 570 | 50 |
| sonnet | 0 | 80 | 200 | 30 | 310 | 40 |
| haiku | 40 | 150 | 200 | 50 | 440 | 50 |
| gpt4o | 150 | 240 | 200 | 90 | 680 | 50 |
| opus45 | 40 | 150 | 200 | 70 | 460 | 50 |
| sonnet46 | 80 | 70 | 170 | 20 | 340 | 50 |
| sol56 | 0 | 130 | 200 | 40 | 370 | 40 |
| **Known eight-model total** | **460** | **1,320** | **1,570** | **490** | **3,840** | **380** |
| Opus 5.5 / Luna | Wait for original 800/model | Wait | Wait | Wait | Not assigned | Not assigned |

No additional poems or correspondence are needed for the eight complete cohorts.
Opus/Luna allocations are calculated after their original collections return. An
unreleased worst-case reserve is 250/250/200/100 new prose works per pending model
(800 each), only if its original collection supplies no usable long roots. That
1,600-request reserve is not predicted need and is not added to the 3,840 known
request cap. The existing 1,588 outstanding baseline works are already in scope.

### Commissioned forms and exact example requests

Journalism uses an equal mix of five complete-work forms: magazine cover feature,
narrative reported feature, in-depth profile, investigative reconstruction, and
reported issue explainer. The 20-work/model pilot has four of each. Topics vary
across the existing subject coverage; reporting situations include institutions,
work, science, culture, infrastructure and daily life. Fictional reporting is
explicitly permitted. Exact-note fidelity is not an admission requirement.

Example journalism request (commissioning approach; the exact executed source
is in the canonical pilot documents linked below):

```text
Write a complete reported cover feature for a general-interest magazine about a coastal town whose seawall has shifted flood risk onto its oldest neighbourhood. The town, people and reporting are fictional; invent plausible scenes, interviews, documents and data. Build the feature around residents facing different choices, the project's history, the engineering dispute and the decisions now before the council. Bring the reporting to an ending that makes the stakes clear. Return only the article. Do not use tools.
```

Other complete-work request forms:

```text
Write a complete self-contained chapter from a historical novel about a night-school teacher whose former pupil returns as the official deciding whether the school will close. Use the teacher's viewpoint and carry the encounter through its immediate consequences. Return only the chapter. Do not use tools.
```

```text
Write a complete personal essay for a book collection about an adult arranging care for a parent while discovering how little the family agrees about independence. Develop the essay through scenes, recollection and reflection, allowing competing interpretations of the same events. Return only the essay. Do not use tools.
```

```text
Write a complete chapter for an introductory handbook for newly elected councillors explaining how a town's drinking-water supply works, from its catchment through treatment, storage, distribution and emergency response. Use a fictional town to connect ordinary operations, a drought and an equipment failure. Explain the decisions, trade-offs and uncertainties faced by the people responsible. Return only the chapter. Do not use tools.
```

These request complete publication forms with substantive scope, without word,
token, paragraph or sentence counts; no AI-style steering, human-source imitation,
continuation, padding or stylistic reroll is requested. Output length still emerges
naturally. These forms have not yet established a usable-long-passage yield.

### Authorized execution protocol

1. Prepare a versioned shared supplemental brief bank. Models receiving the same
   form receive the same stratified brief prefix. Keep the original commissioning
   condition distinct from this long-form supplement; retain exact prompts,
   model IDs, settings, parent groups and split labels.
   The pilot needs 50 distinct briefs shared across models (10 fiction, 10 essay,
   20 journalism, 10 expository), not 380 separately authored briefs. The known
   model caps require at most 700 distinct shared supplemental briefs.
2. Start with 20 journalism works/model and 10 works in each other deficient genre:
   380 requests across the eight complete baselines, included in the caps above.
3. Measure sentence-aligned long roots using the existing capacity rules. Use Jev
   for form/category diagnostics and the existing small spot-check budget. No
   general-purpose bulk reviewer and no fidelity-based exclusion.
4. Release bulk tranches of at most 50 requests per model/genre where the pilot
   averages at least one usable long root/work. If it does not, hold that cell's
   remaining calls and report the measured yield before spending them. This is
   a release decision for new calls, not rejection or regeneration of short works.
5. Stop issuing new work in each cell when its existing long-root quota is covered
   or its first-pass cap is spent. Retain every original outcome and any surplus.
   If a cap proves insufficient, report the residual deficit and observed yield;
   there is no automatic spending beyond this proposal.

Because no length is demanded, no fixed number of calls guarantees the target.
The pilot tests that assumption before the full budget is used. This execution
changes no human selection, genre quota, generator model or training authorization.


### Supplement pilot: source and execution evidence

The fifty [canonical shared briefs](../datasets/generated/briefs/representative-v2-supplement-01/INDEX.md)
are authored and frozen: ten fiction chapters, ten essay/review/personal works,
twenty journalism works (four in each agreed form), ten expository chapters.
Each prompt block is the exact API input; no wrapper is added. All pilot briefs
are labelled train, so pilot-driven commissioning changes do not consume a fresh
held-out prompt set. Bulk briefs retain their own parent groups and split labels.
Original humans and the original 800-brief bank remain unchanged.

Supplement execution report (retained study record; outside this distribution),
pilot batch receipts (retained study record; outside this distribution),
[frozen source hashes](../data/generation-plan/representative-v2/supplement-01/current-freeze.json),
and brief index (retained study record; outside this distribution)
are the current supplement evidence. Authored counts are distinct from sent calls.
The 380 pilot calls are included in the 3,840 cap, not additional to it.

The runner uses the same model IDs, direct provider Batch routes and generous
output ceilings as the baseline. Exact requests, returned text, usage, stop
reasons, model identity evidence and source snapshots stay in ignored
local-data/generation/representative-v2-supplement-01/. Public records contain
metadata, hashes, extraction coordinates and Jev decisions. Every outcome is
retained; failed/empty/refusal outcomes count zero toward useful long-root yield.
There is no fidelity-driven exclusion, generation retry, continuation or expansion.

A model/genre passes only after its complete pilot returns and supplies at least
one disjoint nominal 1,000-word root per requested work on average (maximum two
per work). Passing cells proceed through freshly authored/frozen shared briefs
in tranches no larger than fifty. Cells below threshold are held. Calls stop when
the recorded baseline deficit is covered or the approved cell cap is reached.
The original publication-form condition and this supplement remain distinguishable.
No pending-model reserve, local inference, training or DGX Spark setup is released.


### GPT-4o role amendment

The user confirmed GPT-4o is historical diagnostics only on 5 December. It is
excluded from primary detector training and further top-ups. Preserve the 800
baseline works, exact provenance and the 150 supplement requests accepted before
this decision; collect already accepted results without requesting replacements.
No further GPT-4o generation or bulk Jev review is initiated after the amendment.
The [role configuration](../configs/generator_roles.json) is enforced before
preparing new supplement jobs and by the continuation scheduler. Its unused
allocation is not reassigned to other models. The active seven-model supplement
cap is 3,160; already accepted GPT-4o work remains counted in total paid calls.
The original 380-call pilot receipt is historical fact: 330 calls for continuing
primary models and 50 GPT-4o pilot calls. Training has not begun for any model.

[OpenAI's deprecation page](https://developers.openai.com/api/docs/deprecations)
lists the requested GPT-4o snapshot's API shutdown as 14 January 2027; it was
already [retired from ChatGPT](https://help.openai.com/en/articles/20001051-retiring-gpt-4o-and-other-chatgpt-models).
This amendment changes collection purpose, not past request/model identities.

### Continuation brief bank and live yield results

Passing cells have started new complete-work batches. The fifty pilot briefs
remain unchanged; 620 fresh bulk briefs now bring the shared source bank to 670
(120 fiction, 250 essay/review/personal, 200 journalism, 100 expository), enough
for all active model/genre caps without waiting for unwritten prompts. The
[brief bank index](../datasets/generated/briefs/representative-v2-supplement-01/INDEX.md)
links every source document; each extension has its own immutable freeze record.
Only files explicitly listed in the published freeze are eligible for calls.
The runner safely ignores documents still being authored until a freeze extension
is published. Original source documents cannot be rewritten under that version.

After the complete pilot, Sol6.2 essays averaged0.9 long roots/request and are
held. All other continuing primary-model cells passed at1.1–2.0, including
journalism at1.9–2.0. GPT-4o's0.9 essay/0.95 journalism yields remain diagnostic;
all its cells are now held by role regardless of yield. The live supplement report
records actual batch completion, model/genre yields, reserved calls, remaining
capacity deficits and every next action. A covered target means sufficient
extraction capacity, not an admitted/frozen generated cohort.

Next-tranche sizes use the measured cumulative long-roots/work yield, capped at
fifty calls and the cell's remaining budget. A second root therefore reduces
calls as results arrive. The combined single-owner follower continues accepted
baseline and supplement jobs; it preserves all outcomes and stops new work per
cell at target, cap, role exclusion or failed pilot. There is no automatic
redistribution of retired-model budget, continuation, expansion or stylistic
reroll. All content review is Jev, apart from the already bounded spot checks.
