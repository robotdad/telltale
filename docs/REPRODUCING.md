# Reproducing Telltale

To use the trained detector, start with [QUICKSTART.md](QUICKSTART.md). This guide
is for reconstructing the research and rerunning experiments, not app installation.

The local experiment is complete. A clean source distribution and private model
are available for owner review; see [distribution scope](SOURCE-RELEASE.md). See [release review](RELEASE-REVIEW.md) for remaining work.
Do not run every command in the CLI catalog: many are retained historical steps.

## What is reproducible now

| Layer | Retained inputs and authority | Reproduction status |
| --- | --- | --- |
| Original humans | data/collections/fixed-human-1000-v1/; SOURCE-MAP.md | All 1,000 source segments, selected texts and nested views rebuilt from retained upstream artifacts and public coordinates |
| Mixed humans | data/collections/mixed-human-600-v1.1/; HUMAN-EXPANSION-RECORD.md | All 600 anchors rebuilt from hash-checked decoded local sources |
| Independent generated | data/collections/generated-representative-v2/; GENERATION-RECORD.md | All 9,000 selected units  / 21,600 views rebuilt from 6,774 retained complete works; exact prompt/response provenance remains private pending reviewed bundle |
| Mixed cases | data/mixed-text-v1/full-600-200-v1/; MIXED-COLLECTION-PLAN.md | Existing selected responses, inherited splits and copying diagnostics retained; reviewed AI-only export/reassembly tool implemented |
| CPU and original encoder controls | data/experiments/cpu-controls-v1/; DETECTOR-PROTOCOL.md | Configs/results retained; private input reconstruction and qualified runtime needed for an independent rerun |
| Mixed A/B | data/experiments/ettin-mixed-v3-ab/ and ettin-mixed-v3-thresholds-v1/ | Completed, retained checkpoints; B epoch2 initializes C |
| Mixed C | data/experiments/ettin-mixed-v3-c/; ETTIN-C-EXECUTION.md | Selected epoch1; MIT safe-format package and standalone runtime prepared locally, with exact synthetic parity; privately uploaded and download-verified |
| Gemma | data/experiments/gemma-layout-v2/; document-backend-v1/mixed-run/ | Completed retained comparison; Gemma 500-word inference skipped by agreement |
| API/app | QUICKSTART.md; DEPLOYMENT.md; public/FRESH-DEPLOYMENT.md | Fresh isolated DGX Spark deployment from GitHub and Hugging Face verified, including real inference and browser results; other platforms remain unqualified |

Original generated membership includes historical generators. Training/current mixed
comparisons use the six current models listed in the generation record, not every
model that appears in the old 9,000-unit freeze. Use actual experiment manifests.
Old collection-time `used_for_training:false` fields are not current usage ledgers.

## Install and inspect without spending credits

Use an isolated Python 3.10+ environment and `python -m pip install -e .`.
The standard-library reconstruction and release tools work without Torch or keys.
The legacy encoder extra and uv.lock are not the completed DGX Spark runtime; see
[environment records](../configs/environments/README.md). Do not upgrade the shared
DGX Spark environment as a release-preparation shortcut.

```
python -m prose_detector --help
python -m prose_detector corpus verify-collection-record
python -m prose_detector provenance release-data --help
python -m prose_detector provenance release-audit --out release-staging/review/inventory.json
python -m unittest tests.test_release_data tests.test_generated_export
```

The inventory reads a committed tree, records file hashes/categories/duplicates,
flags obvious structured text fields/credential patterns without printing them,
and reports uncommitted paths. It is triage, not a rights/secret clearance. It does
not inspect private text. Preserve source bytes with `git -c core.autocrlf=false archive`.

## Acquire originals and reconstruct human extracts locally

Acquire originals under their source terms. BNC access may require the reader's
own permitted access; a source URL does not authorize redistribution. Save source
bytes unchanged, then map the public index's source_artifact URI to a local path.
Example local-data/source-map.json:

```json
{"historical://raw/gutenberg/en/1322.txt":"/local/library/1322.txt",
 "study://corpus/bnc/2554.zip":"/local/library/2554.zip"}
```

Complete the map for every URI in the original human index, using references in
SOURCE-MAP.md and HUMAN-COLLECTION-RECORD.md. The tool reads files only; it will not
fetch, replace or normalize a changed upstream edition to make its hash match.

```
python -m prose_detector provenance release-data fixed --records data/collections/fixed-human-1000-v1/human-index.jsonl --map local-data/source-map.json --out local-data/rebuilt/fixed.jsonl
```

This verifies raw/member hashes, source slices, selected texts and every nested
view. It reconstructs BNC XML, blog CSV, Gutenberg text, hosted HTML, OANC and PDR
source ranges directly. The 281 old prior_length_view locators no longer require
private parent-excerpt files. Outputs contain source text plus selected_text/views;
join sample-labels.jsonl by excerpt_id for genre. Do not confuse source text with
the selected longest normalized view. Original source files and freezes are untouched.

For the600-anchor expansion, first decode/extract saved originals using the recorded
source-specific transform (BNC bnc_text in corpus.expand_mixed_collection; original
blog text field; saved Gutenberg decoded text). Map document_id to decoded UTF-8
files. The public index records upstream archive/member, transform and hashes.

```
python -m prose_detector provenance release-data anchors --records data/collections/mixed-human-600-v1.1/human-index.jsonl --map local-data/decoded-source-map.json --out local-data/rebuilt/anchors.jsonl
```

It verifies decoded-source and anchor hashes and recovers before/anchor/after by
exact offsets, preserving line endings. This check starts with decoded originals;
it is not a substitute for the existing upstream XML/CSV validation.

For further human collection use `corpus acquire-mixed --help`: inventory/search
expands the saved local source pool, draft/acquire records approved source intake,
and propose/anchors compile explicit locators. Use `corpus expand-mixed-collection`
and `corpus validate-mixed-collection` for the existing study-specific transforms
and validation, not to overwrite a freeze. Date fields need original-publication
interpretation, not Gutenberg ebook-upload year. New selection is a successor.
These workflows still contain existing-study assumptions; they are not a fully
parameterized new six-genre study wizard.

## Generated works: exact replay versus new collection

A new provider call cannot reproduce an old output byte-for-byte. Exact study
reproduction uses retained generated works, selected response IDs, extraction
coordinates and hashes. A fresh collection uses the same methodology but creates
a new version with new output hashes and possibly new model availability.

A generated parent map is keyed by parent_sha256. Values may be paths to complete
UTF-8 work files or objects selecting a retained normalized JSONL response:
`{"path":"/local/outputs.jsonl","id":"saved-custom-id"}`. The default identity
field is custom_id and text field is text; id_field/text_field can be specified.

```
python -m prose_detector provenance release-data generated --records data/collections/generated-representative-v2/generated-index.jsonl --map local-data/generated-parent-map.json --out local-data/rebuilt/generated.jsonl
python -m prose_detector generation compile-briefs --require-complete
python -m prose_detector generation api-batches --help
python -m prose_detector generation mixed-text --help
python -m prose_detector generation mixed-collection --help
```

The first command is offline and verifies complete works, selected slices and all
views. The compiler reads exact prompt blocks in datasets/generated/briefs/; it adds
no stylistic wrapper. API submit/direct workers are paid operations; only inspect
help during preparation. Keys are read locally and never embedded in public recipes.
Do not run old supervisors against existing assignments or resubmit ambiguous jobs.
Batch/direct fallback and retry rules are in the current generation/mixed records.

Existing `provenance export-generated` stages independent generated-only records
with hash-bound prompt/output safety reviews and exact requested-model provenance.
Its schema predates current work/unit records: it is **not yet an automatic adapter
for all 6,774 parent works**. Preparing that provenance-complete release remains an
explicit task; do not ship reconstructed unit files as a substitute for parent
works, exact independent prompts and complete known request settings.

## Mixed AI-only release and private reconstruction

The release-data export-mixed action consumes benchmark documents.jsonl, rebuilt
private anchors and a manually reviewed JSONL allowlist. Reviews contain id,
text_sha256, requested_model, prompt_sha256, copying_reviewed:true and
output_safe_to_share:true. The hashes bind the document and exact reconstructed
source-bearing request. Approvals are not inferred from no automatic overlap flag.
Pending/quarantined copying cases are excluded until reviewed; keep them private.

```
python -m prose_detector provenance release-data export-mixed --records local-data/document-backend-v1/documents.jsonl --anchors local-data/rebuilt/anchors.jsonl --reviews local-data/publication-reviews.jsonl --out release-staging/mixed-ai.jsonl
python -m prose_detector provenance release-data mixed --records release-staging/mixed-ai.jsonl --anchors local-data/rebuilt/anchors.jsonl --out local-data/rebuilt/mixed.jsonl
```

Only reviewed AI parts and separators are serialized as text. Human parts carry
anchor-part names, original source coordinates and hashes, plus source references.
Offsets use Unicode code points, half-open. The reverse operation verifies every
part and the complete mixed-document hash. No human text/full source-bearing prompt
or arbitrary private fixture fields are exported. Full request settings and exact
prompt-template implementation hashes still need the release provenance sidecar;
this span bundle alone is not the complete generation release. This tool targets
the existing benchmark fixture schema, not every unselected generation attempt.
Human/mixed reconstruction output is restricted to ignored local-data/; exports
to ignored release-staging/. No overwrite, upload, provider or GPU operation occurs.

## Training and inference replay

1. Acquire/license originals; reconstruct human/generated inputs and mixed cases.
2. Verify source hashes, copying admission and inherited author/work/topic splits.
   Use the retained mixed-preflight-v3 manifests and loss weights; 504 unresolved
   copying cases remain excluded. Counts: A 4,056 passages; B 7,373 passages;
   C 16,144 windows (8,322 mixed and7,822 pure).
3. Restore or retrain original passage checkpoints, then A/B. C initializes from B
   epoch2 encoder, discards its binary head and trains a new two-class token head.
   Exact run-config.json and bundle-manifest.json files bind code, inputs and settings.
4. C runs 3 epochs, seed 42, microbatch 2/effective 32, encoder LR 1e-5/token-head LR 2e-5.
   Epoch/cutoff selection uses development data only. Primary selection excludes
   poetry from its objective, while retaining poetry in training and reports.
5. Restore selected C epoch1 and the recorded cutoff. Match tokenizer/backbone
   revision, normalization, window scheduling, BF16 inference and batch size.
   Qualification must reproduce saved scores/highlights, not merely load weights.
6. Recompute per-model/genre/length and span metrics; generate clean public reports
   from numeric outputs. Keep source-bearing diagnostics private. Opened diagnostics
   are not a fresh blind test. Do not tune on those errors and report blind accuracy.

The commands training mixed-preflight, prepare-mixed-ab, run-mixed-ab,
prepare-token-c and run-token-c retain the original flow, but packers/configs contain
DGX Spark/private paths and source-bearing adjudication dependencies. A complete fresh
training wrapper still needs path parameters, a portable locked environment and
public reconstruction recipes for those inputs. No claim of one-command independent
retraining is made. The local [HF candidate](HUGGING-FACE-RELEASE.md) now provides standalone safe-format
inference and exact synthetic parity, including a fresh offline load. This does not
complete the original full training pipeline or an actual Hub download test.

Current checkpoint SHA256:
`1a0a5988660f785a0b1cbc5815c56810e69fb491d9ffda107c04d6bd8accc051`;
backbone jhu-clsp/ettin-encoder-400m revision
`7662476d60abb071a5bd319c9f3074f3072c062d`.
