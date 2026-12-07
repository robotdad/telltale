# Telltale human expansion record

Recorded 6 December 2026. The active new collection is **mixed-human-600-v1.1**:
600 validated units, 400 postwar (66.7%) and 200 prewar. The original
fixed-human-1000-v1 private texts and all eight public collection files retain
their original hashes. No new units have trained a detector. Twelve development parents supplied the completed conditional generation pilot.

The [freeze](../data/collections/mixed-human-600-v1.1/freeze.json),
[metadata index](../data/collections/mixed-human-600-v1.1/human-index.jsonl) and
[validation](../data/collections/mixed-human-600-v1.1/validation.json) are the
authority for actual collection membership and split use.

| Genre | Local source used | Postwar | Prewar | Train | Dev | Calibration | Internal test | Challenge | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fiction | Previously unused BNC works | 100 | 0 | 50 | 10 | 10 | 14 | 16 | 100 |
| Essays/reviews/memoir/personal narrative | Expanded Blog Authorship Corpus snapshot; personal narratives | 100 | 0 | 50 | 10 | 10 | 14 | 16 | 100 |
| Journalism/reportage | Previously unused BNC newspaper articles | 100 | 0 | 50 | 10 | 10 | 14 | 16 | 100 |
| Expository prose | Previously unused BNC nonfiction | 100 | 0 | 50 | 10 | 10 | 15 | 15 | 100 |
| Poetry | Additional locally acquired Gutenberg collections | 0 | 100 | 50 | 10 | 10 | 15 | 15 | 100 |
| Correspondence | Additional locally acquired Gutenberg letter collections | 0 | 100 | 50 | 10 | 10 | 16 | 14 | 100 |
| Total | | 400 | 200 | 300 | 60 | 60 | 88 | 92 | 600 |

Group-aware allocation keeps every author/work/donor component together. Four
genres needed one-unit internal/challenge rounding from the intended 15/15.
There are 283 saved source documents/records, 213 identified author groups and
235 leakage components. Newspaper bylines are unavailable for these 100 units;
article and donor/issue groups are retained, without claiming 100 independent
writers. Known pseudonyms include the combined Edith Pargeter/Ellis Peters group.

## Acquisition and provenance

Upstream discovery expanded the saved local pool. Sixty-three Gutenberg works
were acquired as review candidates; 41 supply the selected poems and letters.
The pinned public blog snapshot expanded from 32 to 128 MiB, with byte-for-byte
agreement over the old prefix. Selected BNC archive members and complete blog
records were copied into immutable local snapshots. Every extract comes from
these saved decoded sources. No original archive or historical dataset was moved
or changed.

Human originals, decoded layout, source decisions, excerpt coordinates, exact
texts, withheld originals and prompts remain in ignored local-data/mixed-text-v1/.
Git records references, source and excerpt hashes, offsets, dates, groups, scripts
and receipts. Prose anchors are sentence-aligned 450–550-word spans with adjacent
context. Poems and displayed letter bodies retain natural boundaries and layout;
source-edition ellipses and footnote markers are retained and not rewritten.

Dates distinguish print-edition evidence from conservative composition upper
bounds. Some prewar works have a verified author-death upper bound rather than an
asserted publication year. Ebook release, webpage modification and corpus release
dates are not writing dates. No GUM/GENTLE or AMALGUM material was admitted to this
collection. Date-field review (retained study record; outside this distribution)
records the Poe finding.

The initial new-collection receipt is preserved as withdrawn. The v1.1 amendment
corrects one Asa Gray excerpt that crossed into the next letter and unifies the
Pargeter/Peters grouping. Other source text and all original 1,000-human artifacts
are unchanged. Neither initial receipt nor corrected collection had model use.

## Validation evidence

Every selected source and excerpt passed hash and coordinate reconstruction,
source/period and genre-allocation checks, author/work caps, split-component
checks and nonoverlapping selected-source intervals. Selected BNC member bytes
were checked against the retained ZIP; all selected blog records were checked
against the expanded saved CSV snapshot. Eight-word-shingle containment at 80%
found no duplicate candidates against the original 1,000 units or within the new
600. The original freeze's nine guarded artifacts still match.

Review included all 200 natural-unit boundaries and attribution, 12 additional
prose opening/middle/end spot checks and the 12 pilot passages. This is not
exhaustive manual reading of every prose unit or an independent historical
bibliography for every source. No helper LLM reviewed the collection. The
repository suite ran 136 tests successfully, with two skips.

## Twelve pilot anchors and exact prompts

The pilot index (retained study record; outside this distribution) records two
development anchors per genre. The complete private review document is
local-data/mixed-text-v1/pilot-review-v1/PILOT-ANCHORS-AND-PROMPTS.md. It shows all
12 anchors and all 36 exact prompts. The prepared Sol/Opus request bodies use
those same prompts, for 72 requests total. **All 72 main responses are collected.** The separate Raven check is also collected. Copying and length results (retained study record; outside this distribution) are the execution authority. No detector has scored this pilot.

The selected fiction passages are by E. Murphy and Natalie Fox; personal
narratives use two distinct blog IDs; journalism uses two newspaper groups;
expository passages cover ballet music and Japanese industrial relations;
poetry uses interior lines of Sidney Lanier's Special Pleading and Joyce Kilmer's
Delicatessen; correspondence uses interior passages from Ignatius Sancho and
George Borrow. Titles, bylines and catalog fields are outside the prompts. Trees
was excluded from the main pilot recognizability review. These choices do not
prove absence from model pretraining.

Each condition has a private hidden original span with exact source coordinates
and hash. The revised full hidden/visible overlap comparison and near-verbatim checks are implemented. Every flagged response has a retained adjudication. The separate Raven diagnostic stays outside main-pilot rates and detector datasets. Copying and shortness are annotations; no response was rejected or regenerated.

Reproduce checks with the existing study Python 3.12 environment:

    python -m prose_detector corpus validate-mixed-collection validate --version v1.1
    python -m prose_detector generation mixed-text status --run main-pilot-12-review-v1

Source-expansion operations and their inputs are implemented in
prose_detector/corpus/expand_mixed_collection.py and
configs/mixed_human_natural_selection.json. The saved frozen version is verified
read-only; future acquisition uses a separate successor version.
