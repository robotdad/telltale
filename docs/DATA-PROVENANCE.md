# Telltale data provenance and publication boundary

## Locations

| Location | Git policy / purpose |
| --- | --- |
| prose_detector/ | Tracked implementation, including generation prompt rendering |
| configs/ | Tracked experiment configuration and adjudications already in this repository |
| data/ | Tracked metadata-only source map, excerpt/usage indices, run records and sampling baseline |
| datasets/generated/ | Tracked dataset documentation and release format; only reviewed generated content may later enter a release |
| local-data/ | Ignored human originals/excerpts, private briefs, logs and intermediate release candidates |
| release-staging/ | Ignored, explicitly reviewed generated export bundles; never an automatic publication destination |
| Established external initial-study directory | Retained originals, models, environments and experiments; not moved into Git |

local-data/locations.json records the existing external paths locally. It is not
a redistribution manifest. New private source copies may use local-data/sources/;
excerpts use local-data/excerpts/. Existing large assets and paths stay in place.
Exact source-bearing correction strings from the earlier collection review now
live in local-data/configs/collection_review_decisions.json. The tracked config
is a hash/pointer; the review builder explicitly loads the private payload.

## Current and legacy generation

The current generated collection is generated-representative-v2. Its parent is an
independent assignment ID, not a human excerpt. Save assignment/topic/variant
and split groups and exact prompt/output hashes. No human source ID, original
publication period or counterpart relationship is fabricated. Human and generated
manifests have separate grouping schemes and fixed partitions.

All 3,078 earlier prompt-complete prose candidates, old private briefs, interrupted
preparation journal and retired helper are preserved externally under
the private generated-legacy-v1 archive. Raw original
study captures remain unchanged. The byte-verified relocation receipt is
../data/usage/generated-legacy-v1-relocation.json. Old plan metadata moved to
../data/history/generation/fixed-human-1000-v1/. These are legacy diagnostics,
not a blind holdout or active training/calibration/evaluation/release inputs.
The 208 incomplete-provenance ad hoc outputs remain separate.

## Required traceability

The user's 5 December decision accepts an exact saved request naming the model
paired with its response as model provenance. A returned provider model ID is
useful evidence when present, not an admission requirement. Do not second-guess
an intact request/response solely because the service omits a returned model ID.

Incomplete generated samples are kept outside this repository in the private
projects/literary-harness/generated-ad-hoc-holdout-v1 directory. The executed
migration moved 208 missing-exact-prompt outputs out of active manifests and
release candidates; data/usage/generated-ad-hoc-holdout-migration.json records
counts and backup hashes without tracking the holdout's per-sample records.
Their allowed use is private ad hoc diagnostics, not training, calibration,
formal benchmark or release. Original evidence remains unchanged externally.

The completed human freeze is fixed-human-1000-v1, recorded in
data/collections/fixed-human-1000-v1/. Its actual execution record is
HUMAN-COLLECTION-RECORD.md. Exact private excerpts/views, immutable selection input,
model-review requests/responses and adjudications are under ignored
local-data/excerpts/fixed-human-1000-v1/. The read-only
verify-frozen-collection command checks hashes, source reconstruction, grouping,
quotas and review admission without changing the collection.
Per-sample public genre labels are in sample-labels.jsonl, joined to the core
human-index.jsonl by excerpt_id. metadata-addendum.json pins the labels to the
unchanged freeze/private-human hashes. The additive label record corrects an
omitted explicit genre field in the core export without altering frozen samples.
verify-collection-record checks this public record without requiring human text.

Each human excerpt records: stable excerpt ID; source and document/work key;
author/work/edition/duplicate groups; genre and period evidence; source URL or
catalog reference; original hash; exact locator (archive member and sentence IDs,
decoded-character offsets, raw HTML byte ranges or poem/letter boundaries);
transformation/version; derived hashes; review status; and planned split.

Retain the exact private excerpt, not just its hash. Length views point back to
the same parent and inherit its groups. Do not guess missing source coordinates;
retain the provenance gap explicitly and resolve it before admission.

Each generation records: independent assignment ID (or historical parent excerpt ID); prompt and brief hashes; exact recorded
user-visible prompt; prompt/template and generator-script revision/hash; requested
model; resolved/reported identifiers and verification evidence; provider/transport;
settings and seed when exposed; raw output/hash; finish/refusal/failure status;
attempt; transformations; and local receipt reference. Do not fabricate unavailable
sampling parameters, hidden system prompts, checkpoint revisions or backend proof.

Each experimental run records: run ID; purpose (training, development selection,
calibration or evaluation); manifest path/hash; excerpt IDs and frozen groups;
code/config/model identities; state and timestamps; and output/prediction receipt
references. A planned record or a split label is not execution evidence. Predictions
must join to run_id and excerpt/generation IDs for diagnostics by source, period,
genre, author, length and generator.

The retired length-v1 provenance importer historically preserved captures while separating
incomplete prompt records into the external ad hoc holdout. It writes tracked
metadata-only indices and ignored private release candidates for complete records.
New runs retain the record-run provenance interface before execution and link their
completion receipts afterward. Old pilots are referenced separately; their full
per-excerpt histories are not claimed migrated by the length-v1 importer.

## Publishing generated examples

The user authorized preparing a generated-example dataset, with scripts, prompts,
model provenance, category/period labels, source references and results/failures.
No push, upload or public release has occurred. No human corpus text is included.

Use an explicit reviewed allowlist for exports. The exporter accepts only generated
records, requires review of output and prompt for human-text leakage, and emits a
fixed field allowlist. It never copies source excerpts, source-bearing analysis,
evidence quotations, credentials, local paths or complete CLI transcripts.

Publish actual observed outcomes and preprocessing decisions. Do not select only
polished outputs, hide refusals or label requests as confirmed model identities.
The current OpenAI receipts often have actual_model_verified=false; preserve that.
Chat-agent outputs lacking an exact recorded prompt remain in the private external
ad hoc holdout, outside active repository sample indices and release candidates.
The importer and exporter both enforce this boundary.

An export bundle includes generated.jsonl, the reviewed prompt fields, a model and
generation-method description, a manifest of checksums and the relevant tracked
scripts/templates. Retain source references and attribution metadata, never the
human passages. Distribution of resulting models is a separate potential release;
keep the associated source terms available for that decision.

## Clean public reports and mixed spans

Publication preparation on 7 December 2026 keeps source-bearing reports private
and creates new public reports from numeric metrics, IDs and source references.
Do not bulk-publish existing reports or attempt to establish their safety merely
by deleting a few visible quotations. Existing reports remain local evidence;
docs/public/ contains clean replacements with input hashes and regeneration code.

For mixed writing, exact full prompts contain human context and remain private.
Publish the template implementation, prompt hash, source/anchor locators and
reconstruction recipe, plus known request settings in a reviewed sidecar. Exact
independent prompts can be included when reviewed free of human text. This is a
specific exception to any older requirement to distribute all exact prompt bodies.
It does not discard their private provenance or permit unknown settings to be invented.

Generated text can itself reproduce human source material. Output copying review
is required before releasing either independent works or mixed AI spans. Automatic
overlap flags are diagnostic; unresolved/quarantined cases are not cleared. Retain
excluded IDs/reasons and avoid claiming a filtered release is the whole study.
The release-data exporter emits reviewed AI parts and human hashes/coordinates,
never human context or full mixed documents. See REPRODUCING.md and RELEASE-REVIEW.md.
