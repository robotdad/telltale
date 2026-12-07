# Generated writing comparison dataset

This directory defines the intended public dataset. No release has been published.
The [release review](../../docs/RELEASE-REVIEW.md) and
[reconstruction guide](../../docs/REPRODUCING.md) record current preparation.
The existing export-generated command uses an earlier record schema; it does not
yet automatically package the current complete-work collection. Mixed AI-only
span export is a separate release-data operation, with human source locators and
copying clearance, never full source-bearing prompts or mixed documents.
Exact saved requested-model provenance is accepted; returned provider IDs are
optional. Samples missing exact prompts are held privately outside this repo in
generated-ad-hoc-holdout-v1 and cannot be exported or counted as clean candidates.
Human source text, excerpts, source-bearing analysis and raw session logs are not
redistributed. Source metadata/references remain in data/ and private artifacts
remain in ignored local-data/ or the established external study tree.

Proposed release records contain: generation ID, parent excerpt reference,
category/period/split, exact recorded user-visible prompt and its hash, prompt
template version, requested model and reported model-identity evidence, transport,
known generation settings (with unknowns explicit), raw generated text and hash,
outcome/review status and preprocessing provenance. The scripts in
prose_detector/generation/ and versioned prompts.py accompany any release.

Use `python -m prose_detector provenance export-generated --help` for the reviewed
allowlist export route. It prepares an ignored local bundle; it does not publish.
The current models, counts and exact prompts are in docs/GENERATION-RECORD.md.
Publication rules are in docs/DATA-PROVENANCE.md.

Git tracks the [approved independent prompts](briefs/representative-v2/INDEX.md),
generation code, [freeze manifest and 9,000 selected-unit records](../../data/collections/generated-representative-v2/).
The generated work bodies and reconstructed excerpts reside under ignored
`local-data/`. A future generated-only release can associate each selected unit
with its complete parent work, exact prompt, generator evidence and extraction
coordinates. The CPU study uses those local texts directly.
