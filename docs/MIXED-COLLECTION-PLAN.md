# Telltale mixed collection plan

Recorded 6 December 2026. The user requested reusable tools, expansion in all six categories, provider APIs, batch-first execution and explicit straggler handling. CoAuthor is excluded because its GPT-3 generations are too old. Mechanistic interpretation is deferred.

**Active full run:** six current generators, 600 anchors × three conditions each,
10,800 cases total. Primary mixed windows are 200 words, with 500 words as a
comparison. The four-model extension was accepted at approximately 15:35 PST;
all-return retention, three total attempts per case and per-model scheduling apply.
See the live execution record (retained study record; outside this distribution).
Earlier two-model counts below describe the initial stage; the six-model expansion
at the end governs current scope.

## Acquisition flow

Discovery searches upstream sources and expands the local library with selected additional works. The local library supplies every train, development, calibration and test extract. Preserve originals, snapshots, URLs, dates and hashes. Existing holdings and prior use are inventory fields and do not restrict discovery to the old pool.

Gutenberg is a main pool across all categories. Its current official catalog contains 62,161 English text entries, including 17,148 matches to our existing holdings index and 45,013 additional titles. Holdings counts describe catalog matches and a selected local file must still be checked. Discovery tags overlap and do not establish admitted genre or original publication date. Gutenberg distinguishes ebook release from original publication dates. [Official catalogs](https://www.gutenberg.org/ebooks/offline_catalogs.html)

The pinned GUM tree has 602 XML documents including supplementary GENTLE types, with 38 fiction, 28 essay, 36 letter, 48 news and ten poetry documents. AMALGUM has 4,682 XML documents including 478 fiction, 808 news and 746 academic documents. Metadata counts are candidates. Dates need source review. For example, the poetry probe gives a 2000 date for a Poe poem. Machine inventories are under data/mixed-text-v1/acquisition/.

## Frozen first expansion

Target 600 new human units, 100 per existing category. Preserve the old 1,000-unit freeze as the reference. Use new work/author groups for this expansion so the new tests can independently check existing detectors. Carry forward five total and four prose units per known author, and two prose extracts per work. Natural poems and letters retain individual-unit identity and donor grouping.

A new work has a canonical work ID absent from the full frozen cohort. A different passage from the same novel, a reprint, or another edition of the same work still belongs to the existing work. An already saved but unused work can qualify. Track work novelty and author novelty independently and apply the existing author-group requirement at admission.

| Category | Target | Acquisition pools |
| --- | ---: | --- |
| Fiction | 100 | Additional Gutenberg novels/stories, GUM source originals, unused licensed BNC works |
| Essays, reviews, memoir and personal narrative | 100 | Additional Gutenberg collections, GUM essay originals, unused eligible BNC/OANC works |
| Journalism | 100 | Additional Gutenberg periodicals/reportage, GUM/AMALGUM news and Wikinews originals |
| Expository prose | 100 | Additional Gutenberg nonfiction, AMALGUM academic originals, GUM textbooks |
| Poetry | 100 | Additional Gutenberg collections with individual poem boundaries, unused postwar BNC poems, GUM/GENTLE discovery leads |
| Correspondence | 100 | Additional Gutenberg letter collections, GUM letter originals, unused OANC-ICIC/BNC letters |

Plan at least 400 postwar units overall, with prewar allowed. Source versions must be dated no later than 2021. Verify the selected edition/work date. No per-site cap is added. Inventory and review establish actual genre/period capacity before admission. Report a shortfall without adding new strata.

Intended partitions per category are 50 train, 10 development, 10 calibration, 15 internal and 15 source challenge. Author/work grouping takes precedence over exact rounding and achieved counts are recorded before freeze. Acquisition does not imply detector training.

For prose retain an approximately 500-word anchor and surrounding human context. Save the full original and paragraph layout. Natural forms require poem/letter boundary review. Short complete units can support prepend/append. Infill requires real context within the selected unit. Record actual eligible-condition counts.

## Conditional pilot and full-collection design

Start with 12 anchors, two per genre, and the existing Sol and Opus API models. Three conditions give at most 72 pilot requests. The proposed complete 600-anchor run is at most 3,600 requests across those two models. The user authorized and completed the 72-request main pilot plus one separate Raven request. The full 600-anchor run remains the next collection stage; pilot outputs are retained for reuse.

Choose less recognizable passages for all 12 main anchors. At review, skip iconic openings, commonly quoted passages, and excerpts whose supplied context readily identifies the title or missing text. A less recognizable passage by a familiar author is eligible if it meets the collection's work and author rules. Record the reviewer decision and omit title, byline, and catalog metadata from generation prompts.

Reserve one standalone append request on Poe's *The Raven* as a recall check, using one of the pilot models and the same append prompt and settings. Supply the opening stanza as context and withhold the next stanza. Record overlap and whether the model reproduces the next stanza in full. This was authorized and completed as one separate request beyond the 72-request main pilot. Keep it outside main pilot totals and detector datasets.

Append creates human → AI. Prepend creates AI → existing human text. Infill creates human → AI → human. Request coherent new text only, with no author imitation, AI-style instruction or word count. Before submitting, record the exact adjacent original after the anchor for append, before the anchor for prepend, or between the visible flanks for infill. Save its offsets and hash privately and keep it out of the prompt. Record conditions with no original span as ineligible for withheld-original scoring. Render exact prompts in the versioned tool.

Assembly preserves human spans byte-for-byte and inserts only returned text. Store original/final offsets, source hashes, request body, prompt hash, model, settings, raw result and stop reason. Every derivative inherits its parent group and split. Keep short, copied, truncated and wrong-form responses with diagnostics. The tool marks eight-word normalized visible-context matches as copy candidates. Add the following withheld-original check before interpreting pilot detector scores.

- For comparison only, normalize Unicode with NFKC, casefold, and tokenize into words with internal apostrophes retained. Standardize curly apostrophes. Preserve line boundaries separately for verse. Compare the returned span with both the withheld span and the visible prompt context and store the two results independently.
- For the withheld span, report the longest exact contiguous match in words and the percentage of returned words and withheld words covered by any shared contiguous match of at least eight words. Count each covered word once. Flag exact overlap at eight words, a full normalized span match, or an exact complete verse line of at least four words. For verse, record matching line counts and review refrain or other phrase repetition.
- Flag near-verbatim candidates when an aligned pair of contiguous spans of at least 12 words on each side has token edit distance at most 20% of the longer span. Record the matched offsets and review all exact and near-verbatim flags before classifying them as substantive copying or incidental overlap. Review shorter returns against the withheld original directly.
- Report checked and unscorable response counts and the confirmed overlap rate by model, genre, and condition. Keep all returns and report detector results for the full main pilot and separately for assessable inserts with no confirmed substantive copying. Preserve the model-returned span boundaries even when the inserted wording matches the human original.

Keep pure human controls for all three conditions. Derive context and generated-span length ladders from retained responses. Do not rerun generation to match the human continuation or improve a detector score. Originals, mixed text and echoed human text stay private. A generated-only public release requires removing human-source echoes.

## Reusable tool sequence

All commands use the common entry point.

    python -m prose_detector corpus acquire-mixed inventory --source gutenberg
    python -m prose_detector corpus acquire-mixed search --source gutenberg --genre poetry --query poems --limit 20
    python -m prose_detector corpus acquire-mixed inventory --source gum --limit 24
    python -m prose_detector corpus acquire-mixed inventory --source amalgum --limit 8
    python -m prose_detector corpus acquire-mixed draft --source gum
    python -m prose_detector corpus acquire-mixed acquire --manifest PATH
    python -m prose_detector corpus acquire-mixed propose --manifest PATH --out PRIVATE_PATH
    python -m prose_detector corpus acquire-mixed anchors --manifest PATH --out PRIVATE_PATH
    python -m prose_detector generation mixed-text prepare --run NAME --anchors PRIVATE_PATH --config configs/mixed_text_pilot.json
    python -m prose_detector generation mixed-text submit --run NAME
    python -m prose_detector generation mixed-text status --run NAME
    python -m prose_detector generation mixed-text watch --run NAME
    python -m prose_detector generation mixed-text request-direct --run NAME
    python -m prose_detector generation mixed-text assemble --run NAME

Gutenberg inventory/search refreshes upstream catalog metadata. GUM/AMALGUM refresh the upstream Git branch and pin a revision without checking out human text into code Git. Candidate originals are downloaded locally for review. Source-review upgrades preserve earlier decisions and original bytes. Anchor compilation requires approved dates/rights and explicit offsets.

The acquisition JSONL has document_id, URL, genre, authors, work_id, format, review_status and date/rights evidence. Candidate intake can have an unknown year. Approved anchor specs add unit_id, group, split, before_start, anchor_start, anchor_end and after_end into the saved decoded text. Optional eligible_conditions restrict applicable operations. Content/date/genre and natural-form boundary review remain deliberate decisions. Retrieval, hashing, review-queue construction, prompt compilation, transport, polling and assembly are machinery.

All source-bearing artifacts live under ignored local-data/mixed-text-v1/. Public records contain metadata and hashes. A generation config lists model keys, conditions and request_cap. Prepared artifacts are hash-bound. Caps, duplicate IDs, historical-only GPT-4o, cross-split groups and changed inputs fail before submission. Credentials use the existing process/user-registry/.env precedence and are never printed.

## Batch and stragglers

Use Batch by default. The deterministic background follower polls once per minute. Status shows provider counters, elapsed time and retained responses. A six-hour review suggestion identifies possible stragglers and does not trigger a paid rerun.

Direct fallback requests cancellation, waits for terminal status, downloads partial results and reconciles custom IDs. Retain completed failures/refusals as outcomes. Send only the remaining reconciled unexecuted/cancelled assignments. A missing completed result blocks replay. Exclusive started markers and per-request response files prevent blind replay after timeouts or ambiguous submissions. Direct requests use up to four concurrent calls per model. Completed tasks are retained across restart.

After collection record actual model/genre/condition counts, lengths, outcomes, copying diagnostics, span reconstruction and split use. Freeze only the validated collected version. API runner validation uses offline/mocked fixtures until the real pilot anchors are ready.

## Layered app experiment

Score the submitted text through the agreed primary path. If it flags, try a small recorded typography-rendering transformation and keep both scores and the transformation. Show instability or refer for review when it changes sharply. Do not silently interpret that flip as a reliable human verdict.

Validate selective rechecks on human controls, generated text, Markdown, verse and real asterisks/math symbols. Avoid blanket punctuation stripping. A later ensemble can use Ettin first, with Gemma and potentially Inkling as second-pass evidence if measured gains justify latency. Decision-model and mechanistic-feature layers are future experiments. Mech interp is deferred now.

## Current state

The user authorized acquisition/validation of the 600 new human units. Execution is complete in the separate **mixed-human-600-v1.1** freeze: 100 per genre, 400 postwar and 200 prewar. The original 1,000-human freeze is unchanged. The [human expansion record](HUMAN-EXPANSION-RECORD.md) gives actual sources, partitions, review scope, validation and the retained boundary/grouping amendment. Treat the allocation table above as its design; the execution record governs actual membership.

All 12 main pilot anchors come from development. Recognizability review excluded iconic supplied context, including Trees. Their interior excerpts omit title/byline/catalog fields from prompts and retain source-bound hidden originals for append/prepend/infill. There are 36 exact prompts and 72 completed Sol/Opus requests. The private full review document is local-data/mixed-text-v1/pilot-review-v1/PILOT-ANCHORS-AND-PROMPTS.md. All 72 main responses and the separate Raven response are retained. Sol completed through Batch; Opus yielded 32 recovered Batch responses and four regular responses after cancellation. The full-set batch has not been submitted. Copying and length results (retained study record; outside this distribution) govern the completed pilot.

The revised hidden-original and visible-context checks are implemented and tested: exact runs/coverage, verse lines, full spans and exhaustive >=12-word, <=20%-edit contiguous-span existence checks. All copying flags are reviewed. Main pilot: one confirmed hidden-original copy (Opus poetry infill), zero visible echoes; the separate Raven control also copied its hidden continuation. No detector scoring has run. The suite passes 142 tests with two skips.

## 6 December length and model-role decision

The new mixed-text model matrix remains `gpt-6.2-sol` and `claude-opus-5-5`.
`claude-opus-4-5-20251101`, `claude-sonnet-4-6` and `gpt-5.6-sol` now join
`gpt-4o-2024-11-20` as historical diagnostics only. Preserve their retained text,
freezes and existing checkpoint evidence; exclude them from future primary training
and new generation. The generation record and role configuration capture the amendment.

A 1,000-word AI insert is not required for this mixed-writing collection. Evaluate
200-word scanner windows first, with 500-word windows as a comparison where available.
A scanner window's total length and its AI-origin word count/fraction are separate
measurements. A short AI insertion remains useful for testing boundary dilution;
200 words is not a blanket minimum for every generated span, poem or letter.
Requests remain free of length instructions, padding and automatic continuations.

The locked pure-passage results at the original 0.5 cutoff support testing 200-word
inputs, but do not establish mixed-window accuracy or localization performance.
Include both the 200-word-trained and 500-word-trained Ettin checkpoints on
200-word inputs; retain Gemma as the parallel comparison. Checkpoints, thresholds
and original pure-text tests remain unchanged. No mixed scoring or full batch has
started. A bounded length-refill mechanism (three total attempts per case, all
outcomes retained) remains a proposal; exact per-condition eligibility and quotas
must be recorded before executing refills. Do not reroll by fidelity or detector score.

## Authorized full run: 200-word windows and bounded length retries

The user authorized the full batch on 6 December 2026. Primary scanner windows
are 200 words; 500 words is a comparison where available, with no 1,000-word
requirement. The fixed matrix is 600 anchors, append/prepend/infill, and two exact
requested IDs: `gpt-6.2-sol` and `claude-opus-5-5` (3,600 cases). The 72 pilot
responses are first attempts for their cases, not extra independent samples.
The initial full submission contains 3,528 previously unrequested cases plus six
length retries for pilot cases: 3,534 requests. The other 66 pilot returns already
meet the primary length rule.

A case is one requested model × parent human anchor × condition. Length eligibility
requires a returned nonempty AI span plus human text totaling at least 200
whitespace-separated words. A 200-word window crossing the origin boundary is
therefore possible. Do not require 200 AI words. Track AI words, human words,
assembled length and 500-word eligibility independently; short inserts are valuable
mixed-writing cases. Do not retry solely to reach the 500-word comparison.

Keep every return and all attempts with exact prompt/model hashes, source offsets,
parent groups and inherited splits. Keep the unconditional first-return population
separate from first length-eligible selections. Retry only a measured assembled
length shortfall, using the unchanged prompt and requested model. Stop at the first
length-eligible return or three total attempts, including the pilot. After the third
shortfall, put the case in the persistent-failure review queue. No padding, model
length request, automatic continuation, fidelity reroll, copying reroll or detector
score reroll. Refusals, empty/error outcomes and ambiguous transport states go to
review rather than automatic length refills. Truncated text is retained with its
stop reason and measured length; it does not trigger a content reroll.

All 600 anchor derivatives reconstruct against saved originals. Prose retains the
frozen anchor and surrounding context; natural forms use contiguous interior
verse lines or sentence spans within the frozen poem/letter. The 12 approved pilot
anchors and exact prompts remain unchanged. Each hidden original stays outside
its prompt and is retained privately for the established copying checks. No human
freeze, source membership, parent grouping or split is changed.

Configuration: configs/mixed_text_full.json. Commands:

    python -m prose_detector generation mixed-collection prepare
    python -m prose_detector generation mixed-collection advance
    python -m prose_detector generation mixed-collection status
    python -m prose_detector generation mixed-collection watch

The lightweight local supervisor collects terminal batch results and reserves only
eligible retries after reconciliation. It uses no reviewer/model calls or GPU.
The theoretical ceiling is 10,800 attempts across all cases, including the 72 pilot
returns; successful cases stop immediately. Reconcile ambiguous/missing outcomes
before any replay. A transport failure or six-hour straggler stops the supervisor
for review. No automatic direct fallback or extra rounds beyond three per case.
The assistant need not remain active after launch. Execution receipts, versioned
model counts and the review queue live in data/mixed-text-v1/full-600-200-v1/.
Detector scoring remains a subsequent stage after copying/length validation.


Full submission accepted at approximately 15:06 PST on 6 December 2026. See the
execution record (retained study record; outside this distribution) and
launch receipt (retained study record; outside this distribution).
The lightweight collector was started through scripts/windows/start-mixed-collection.ps1;
the assistant does not need to remain active while providers process the work.

## Per-model refill scheduling amendment

User directed that one model's pending batch must not delay another model's
length retries. The scheduler now waits only for pending cases of the same model,
while retaining reconciliation and the three-total-attempt case cap. Batch shard
numbers identify submissions, not a case's attempt count; the case ledger governs
the cap. At approximately 15:30 PST, gpt-6.2-sol's 312 measured shortfalls were
accepted as a separate batch while claude-opus-5-5's first full batch remained
pending. All original accepted jobs and outcomes remain unchanged.

The primary pure-text collection covers six current generators (1,000 frozen
units each), but the authorized mixed-text matrix covers only gpt-6.2-sol and
claude-opus-5-5. gpt-6.1-terra, gpt-6-luna, claude-sonnet-5-5 and claude-haiku-5-5
have not been launched for this mixed collection. Expanding the same 600 anchors
and three conditions to those four would add 7,200 first requests before bounded
length refills; that expansion is not part of the current paid scope.

## Authorized expansion to six current generators

The user approved adding all four remaining primary generators on 6 December 2026:
`gpt-6.1-terra`, `gpt-6-luna`, `claude-sonnet-5-5` and `claude-haiku-5-5`.
Each receives the same 600 frozen human-anchor derivatives and three conditions:
1,800 first requests per added model, 7,200 new requests total. All six current
models therefore cover 10,800 cases, with a theoretical maximum of 32,400 total
attempts including reused pilot returns. The three-total-attempt case cap and
200-word mixed-window rule, 500-word comparison, unmodified prompts, no length
instructions, all-return retention and independent per-model refills remain unchanged.

Append the new model cases through the hash-bound extension manifest; preserve
the original two-model base configuration, case manifest, anchor manifest, accepted
batch jobs and responses. No old request is resubmitted as part of expansion.

    python -m prose_detector generation mixed-collection extend-models

The extension adds model coverage only. It does not change source membership,
extraction coordinates, inherited partitions, historical generator roles, detector
checkpoints or scoring thresholds. All source-bearing material remains private.
The lightweight collector continues after the launch; the assistant need not watch.

## Completed-model validation and short-form closeout

User directed validation of completed models while Opus runs, with copying and
length results shown before detector scoring. Retain all short poetry and
correspondence responses and make no further generation requests for those genres.
The length-closeout receipt under the full run directory governs this amendment;
already accepted jobs are still collected without cancellation or replay. Short
cases are retained_short_form, not discarded or a reason to reopen collection.

CPU-only validation snapshots completed model cohorts, leaving pending models and
the separate Raven control outside this snapshot. Reconstruct all 600 derived
anchors from saved originals; verify exact provider request prompts, model IDs,
request/response counts, prompt and text hashes, split/case/attempt lineage.
Run the existing exact and exhaustive near-verbatim checks separately against the
hidden original and visible context for every saved attempt, including short returns
and superseded length retries. The native whole-span edit-distance implementation
computes the same token Levenshtein metric as the Python reference; thresholds and
normalization are unchanged. Two CPU workers, no GPU, reviewer-model/API calls or
detector scoring. Flag counts are candidates pending adjudication, not confirmed
copying rates. Cached task receipts bind inputs and implementation hashes.

Length reports preserve first-attempt distributions and all returns. The analysis
view uses the first length-eligible attempt per case, otherwise the first nonempty
short return. Report AI-span length separately from assembled-document eligibility
for 200- and 500-word windows, by exact requested model ID and genre. Keep every
source-bearing string private. The metadata report and copying review queue are
under data/mixed-text-v1/full-600-200-v1/validation-completed-v1/.

    python -m prose_detector review validate-mixed prepare
    python -m prose_detector review validate-mixed run
    python -m prose_detector review validate-mixed status

The initial snapshot contains completed gpt-6.2-sol, gpt-6.1-terra,
claude-sonnet-5-5 and claude-haiku-5-5 cohorts. Pending Opus/Luna responses remain
with the generation collector. Do not interpret partial copying counts as a clean
collection or start detector scoring before the user reviews these diagnostics.

## Opus regular-API route amendment

The user directed moving claude-opus-5-5 off Batch. A dedicated background worker
owns the original accepted Opus shard: request cancellation, wait for terminal
status, retrieve every outcome, retain completed/error responses and replay only
explicit canceled/expired requests through the regular Messages API. A missing
terminal outcome blocks replay. Saved exact request bodies, custom IDs, source
coordinates, model identity, case/split groups and prompt hashes stay unchanged.
Four concurrent regular calls use the existing one-response policy and token ceiling.
Every completed response is saved individually and the partial outcome manifest is
updated atomically, so actual progress is visible before the whole model finishes.
A timeout leaves its started marker and blocks blind replay; queued calls stop on
an error until reconciliation. No new short-form length generation is allowed.

The general collector skips jobs owned by the dedicated direct worker and continues
Luna and other models independently. CPU validation stays separate. Direct route
setup and cancellation/recovery receipts remain under the original Opus job; public
metadata is recorded under the full collection directory. No detector scoring.
The already-submitted gpt-6-luna retry batch remains on Batch; the user changed
only Opus's route. Its 343 requests were accepted at 15:45:32 PST, and a live check
at approximately 16:19 PST showed zero completed/failed after 33.7 minutes.

## Luna regular-API route and completed Opus validation

The user directed moving gpt-6-luna's existing 343-request retry batch to the
regular API after its prolonged zero-completion delay. OpenAI accepted cancellation
at approximately 17:39 PST. The dedicated mixed-direct worker waits for terminal
status and reconciles downloaded completed/error results before replaying only
confirmed unexecuted requests, with four concurrent regular calls. This finishes
existing assignments and does not create another round of short-form length
requests. The general collector remains independent. All responses and started
markers are retained; no blind timeout replay or detector scoring.

Opus is complete and was added to the validation snapshot using review validate-mixed
extend. The original four-model snapshot/lengths/report are preserved under history.
Prior task receipts are reused only if source input hashes and every copying
algorithm hash are unchanged; scheduler/report changes alone may extend coverage.
Only Opus's two additional tasks (36 pilot and 1,765 full-run responses) require
new copying computation. Validation now covers five completed cohorts, 9,000 cases
and 11,133 returned attempts. Luna remains outside this snapshot until collected.

## UTF-8 derived-view repair

A Windows-default text read stopped Luna after 11 normalized responses. All 16
started requests had valid saved raw JSON and were resumed from cache after
explicit UTF-8 reads were installed. An audit found four already-normalized Luna
views affected by the same reader; replay rebuilds these from the saved responses.
Five earlier derived views were also corrected: two full-run Opus, two pilot Opus,
and the separate Raven control. Raw provider bytes, exact requests and human
sources remain unchanged, with prior derived artifacts archived. The Raven
encoding artifact previously attributed to the return was introduced locally.

The two affected Opus copying tasks were invalidated and restarted. Prior checks
for the other four models remain valid and cached. The validation refresh command
archives its preceding scope/report/selected-view snapshot before rebinding hashes.
Pilot/Raven assembly and copying reports are regenerated against the corrected
UTF-8 views, with the Raven annotation's output hash amended explicitly. This is
correct decoding of provider JSON, not punctuation cleaning or generated rerolls.
Scoring remains gated on review of the corrected copying/length diagnostics.
