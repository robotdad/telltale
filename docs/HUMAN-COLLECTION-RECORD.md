# Telltale frozen human collection record

**Status: FROZEN — human collection closed.**

Collection: **fixed-human-1000-v1**. Executed under the user authorization of 5 December 2026.
Frozen at 2026-12-05T22:23:37.381199+00:00. This record is generated from the actual manifest, not a revised proposal.

| Genre | Actual selected sources | Human units | Postwar / prewar | Train / dev / calibration / internal test / source challenge | Still to acquire |
| --- | --- | ---: | ---: | ---: | ---: |
| fiction | hosted-novels: **4**; gutenberg-postwar: **20**; gutenberg-historical: **30**; bnc: **196** | 250 | 220 / 30 | 150 / 25 / 25 / 46 / 4 | **0** |
| essays reviews memoir personal narrative | bnc: **67**; pdr: **59**; blog-authorship: **84**; gutenberg-historical: **40** | 250 | 210 / 40 | 100 / 20 / 20 / 26 / 84 | **0** |
| journalism reportage | gutenberg-historical: **20**; bnc-today: **12**; oanc-slate: **168** | 200 | 180 / 20 | 120 / 20 / 20 / 28 / 12 | **0** |
| expository | gutenberg-historical: **10**; oanc-expository: **67**; bnc: **23** | 100 | 90 / 10 | 50 / 15 / 15 / 20 / 0 | **0** |
| poetry | gutenberg-historical: **30**; bnc: **70** | 100 | 70 / 30 | 35 / 10 / 10 / 15 / 30 | **0** |
| correspondence | gutenberg-historical: **45**; gutenberg-shoghi-letters: **5**; bnc: **30**; oanc-icic: **20** | 100 | 55 / 45 | 45 / 10 / 10 / 15 / 20 | **0** |
| **Total** | Agreed source allocations met exactly | **1,000** | **825 / 175** | **500 / 100 / 100 / 150 / 150** | **0** |

The 800 long-prose units have nested 200/500/1,000-word views. The 100 poems and 100 correspondence units retain natural length and verse layout.
No new source download was needed. No source or genre allocation changed; no grouped split rounding was required.

## What was done

- Selected the full allocation from retained local sources; originals and earlier collections were not overwritten.
- Reconstructed all 1,000 units from exact source locators; verified source/derived hashes and nested views.
- Checked source/genre/period and split totals, author aliases, work/author caps, donor caps, reserved source groups, and exact/near duplicates.
- Screened every selected text with existing local Llama 3.1; retained exact private requests/responses. Assistant adjudication resolved every retained flagged item.
- Rejected mixed-author blog reposts and source artifacts; corrected poem/letter extraction boundaries and replaced affected units within the agreed cells.
- Materialized private frozen excerpts, views and review evidence, plus a metadata-only Git record.

## Holdouts

The 150 source-challenge units are 84 posts from 84 distinct blogger IDs; one passage each from Little Brother, Accelerando, Scratch Monkey and The Rapture of the Nerds; 12 Today newspaper articles; 30 historical Gutenberg poems; and 20 ICIC letters.
Doctorow/Stross coauthorship connects the four hosted works. Selected challenge poets are reserved across genres. The entire ICIC pool stays outside fitting; 20 ICIC letters do not establish 20 independent writers.
All author/work/source groups remain within one partition. 20 prior-pilot author/document-overlap units are reserved from fresh final-test claims.
Internal test and source challenge are separate final holdouts. Development and calibration have distinct roles and are group-disjoint.

## Verification

- Source reconstruction: **1,000 / 1,000 passed**.
- Valid selected-text model screens: **1,000 / 1,000**. Retained flagged units with content-bound assistant adjudications: **32**.
- Cohort audit passed. No eight-token-shingle pair reaches 80% containment; no group crosses partitions.
- Limits: five total units and four long passages per attributed author identity; two long passages per work; five per anonymous BNC donor-document. ICIC is the agreed reserved-source exception.
- Exact prior long-view reuse: **361 units**. Shared source documents are recorded separately; they do not imply identical excerpts or reusable generated counterparts.
- Public human-index SHA-256: 4d5e3b8b06007032e168cd70bd5a53f30383df2b9042f01588d6360b1abb5d98.

Identity groups come from metadata and aliases, not independently verified people. Period labels retain their source evidence basis. Corpus/ebook release dates are not asserted as composition dates.
Some historical correspondence is source-edited as distributed (notably Bancroft), not an unabridged autograph. Source-distributed placeholders, HTML entities and internal quotations are annotated for diagnostics. No OCR repair or human-text rewriting occurred.
Review means source reconstruction, all-text model-assisted structural screening and bounded assistant adjudication. It does not mean exhaustive line-by-line manual reading of every long passage.

## Canonical files

- [Freeze manifest](../data/collections/fixed-human-1000-v1/freeze.json)
- [Selected human index](../data/collections/fixed-human-1000-v1/human-index.jsonl)
- [Per-sample genre labels](../data/collections/fixed-human-1000-v1/sample-labels.jsonl), joined by excerpt_id. The [metadata addendum](../data/collections/fixed-human-1000-v1/metadata-addendum.json) binds these labels to the unchanged frozen human-text hash; the initial core index export omitted the explicit genre field.
- [Validation receipt](../data/collections/fixed-human-1000-v1/validation.json)
- [Review ledger](../data/collections/fixed-human-1000-v1/review-ledger.jsonl)
- Private excerpts, views and frozen review evidence: ignored local-data/excerpts/fixed-human-1000-v1/.
- [Approved plan](HUMAN-SAMPLE-PLAN.md) and [source map](SOURCE-MAP.md).

## Collection is closed

The saved collection was reopened read-only and all 1,000 source reconstructions,
private/public checksums, review gates and cohort checks passed again. The public
record can also be verified without private text using
python -m prose_detector corpus verify-collection-record.
All **52 repository tests passed**, including frozen-record/schema checks and
checks that public indices contain no human-text or prompt payload fields.
Git attributes preserve checksum-pinned bytes across platform checkouts.

Do not overwrite this version, silently replace rows, or reopen collection for a new coverage dimension. Record any later discovered defect against this version; a replacement collection requires an explicitly versioned successor.
Human originals/excerpts remain Git-excluded. No corpus text was published. Later experiment manifests record completed training use.
For status, open this exact repository record in the Codex document canvas/panel. Consult its manifests and receipts rather than creating another interpretation.
