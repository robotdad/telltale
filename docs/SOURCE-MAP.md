# Telltale source map

Generation models, independent assignment counts and exact prompt templates
are recorded in [GENERATION-RECORD.md](GENERATION-RECORD.md).
The original human freeze remains closed. The separately authorized expansion
is governed by [MIXED-COLLECTION-PLAN.md](MIXED-COLLECTION-PLAN.md). Upstream
discovery expands our local library; saved local originals supply all split
extracts. The historical allocation tables below describe the original study. The separate [executed 600-unit expansion](HUMAN-EXPANSION-RECORD.md) records 300 BNC prose units, 100 dated personal blog units and 200 Gutenberg poems/letters; 400 are postwar.

Updated 5 December 2026. This is the canonical source map. It distinguishes origin
collections, local originals, admitted excerpts and actual experimental use.
Do not turn a sample quota into a claim about a source's capacity.

## Decisions

The project studies provenance classification and writing diagnostics separately.
It is non-commercial research. Human originals and excerpts are private local
research inputs. Potential publication covers methods, code, source references,
generated examples and models, not the human corpus.

Prewar writing is allowed. The study should remain majority postwar, using 1945
as its operational boundary and 2021 as its latest human-writing year. Date
fields describe their evidence: original publication, edition, composition,
corpus release and snapshot are not interchangeable.

Internet Archive book/OCR acquisition, OCR repair and LLM rewriting of human text
are excluded. Toast is excluded by user decision, as are other sources whose
reuse/provenance remains unresolved. Previously saved originals remain inactive;
they are not a standing acquisition/review task. Source admission still requires
checking a specific passage; an active source is not blanket approval of its text.

## Active human source families

| Registry ID | Origin / local inventory | Genres and period | Planned use |
| --- | --- | --- | --- |
| bnc | Complete licensed archive; 3,141 written source documents | 431 prose-fiction, 30 poetry, 100 biography, 486 newspaper, 24 correspondence/email documents; additional nonfiction. Mostly late twentieth-century metadata; original dates checked on selection | Main prose/poetry/correspondence pool. Reserve Today newspaper and overlapping identifiable authors for source challenge |
| oanc | Distributed text and metadata already local | 4,531 Slate files, 32 Verbatim files, 45 OUP chapter files, 179 travel files, 1,391 technical files, one Eggan novel; dates may include corpus release | Prose pool; chapters/issues are not independent works; no technical backfill for literary genres |
| oanc-icic | 245 letter files already local; earlier 95 was a selected subset | Professional/fundraising correspondence, distributed 2003/2004 metadata | Entire pool reserved from fitting; select 20 deduplicated natural letters for proposed source challenge; unidentified writers are not independent author evidence |
| pdr | 126 local essay source-review records, 118 accepted for prose sampling | Modern essays about historical subjects; 61 long bundles prepared, 59 complete matched sets outside quarantine | Essay/review pool, selected passages reviewed separately. Historical subject dates do not date the essay |
| gutenberg-historical | 17,099 raw English titles already local on H: | Overlapping discovery tags: fiction 6,212; poetry 1,100; correspondence 348; essays/memoir 1,601; periodical/reportage 623; expository subject candidates 1,199 | Prewar pool across genres. Collector author cutoff is not selected-edition/translation date proof. Use raw originals, not historical cleanup outputs |
| gutenberg-postwar | 47 newly saved works; 24 postwar source-note dates, 11 prewar/mixed, 12 date-unresolved | Existing acquisition emphasized 1950s fiction; Gutenberg itself spans all genres | Supplement; select verified dates and actual genre, not ebook release year. 23 long candidates remain unapproved |
| blog-authorship | 32 MiB dated 2004 corpus prefix: 371 posts >=1,050 words from 158 IDs | Personal narrative/reflection candidates; original corpus explicitly permits non-commercial research | Proposed independent-source challenge: 84 distinct blogger IDs. Inspect for reposts/quotations and preserve IDs |
| doctorow-little-brother | Author-hosted text and terms already saved | Novel, 2008; CC BY-NC-SA 3.0 recorded | One proposed source-challenge passage; group with all Doctorow material |
| stross-accelerando | Author-hosted full text and release page saved | Novel, 2005; work links CC BY-NC-ND 2.5 | One proposed source-challenge passage |
| stross-scratch-monkey | Author-hosted index and all five parts saved | 1993 version; index links CC BY-NC-ND 2.0 | One proposed source-challenge passage |
| doctorow-stross-rotn | Official full text and release page saved | The Rapture of the Nerds, 2012; CC BY-NC-ND 3.0 | One proposed source-challenge passage; coauthorship connects the Doctorow/Stross group |
| gutenberg-shoghi-letters | Gutenberg 19274 text and terms saved | 82 dated letter headings: 38 pre-1945, 44 from 1945 onward; secretarial contributions included | Up to five natural letters in one conservative collection group; non-commercial, unchanged-text terms recorded |

Work-specific terms remain attached to receipts. A download/research license is
not a blanket statement about arbitrary later distributions of models or text.

## Inventory and sample sizes are separate

The saved Gutenberg catalog has 62,124 English text entries. Discovery tags
overlap: 21,983 novels/short stories, 4,120 poetry, 4,534 essays/letters/speeches,
710 journalism/media/writing and 3,718 periodicals. Catalog ebook release dates
do not give original publication periods. The full Blog Authorship Corpus has
681,288 posts from 19,320 blogger IDs; only a prefix is local.

The reproducible local inventory is generated with:

```powershell
python -m prose_detector corpus inventory-human-library --study LOCAL_STUDY --historical HISTORICAL_ROOT --out NEW_OUTPUT_DIRECTORY
```

The December 5 inventory snapshot is referenced in data/source-map.json. It
includes metadata-only document rows, candidate poem/letter divisions, long-news
structural candidates, original-input hashes and acquisition receipts. Structural
counts are not certified boundaries, authors or approved training samples.

## Current sampling baseline

The agreed allocation has been executed and frozen as **fixed-human-1000-v1**.
The [actual collection record](HUMAN-COLLECTION-RECORD.md) and
data/collections/fixed-human-1000-v1/freeze.json are the authority for selected
samples, provenance, holdouts and completed checks. Collection is closed; zero
additional acquisition remains. Training and DGX Spark setup remain paused.

The [approved collection table](HUMAN-SAMPLE-PLAN.md) preserves the pre-execution
inventory and estimates. data/study-sample-plan.json now points to the actual
freeze; it is not permission to train.

| Genre | 1945–2021 | Pre-1945 | Human units |
| --- | ---: | ---: | ---: |
| Fiction | 220 | 30 | 250 |
| Essays/reviews/memoir/personal narrative | 210 | 40 | 250 |
| Journalism/reportage | 180 | 20 | 200 |
| Expository | 90 | 10 | 100 |
| Poetry | 70 | 30 | 100 |
| Correspondence | 55 | 45 | 100 |
| Total | 825 | 175 | 1,000 |

The 800 long prose passages supply the 200/500/1,000-word comparison. The 200
poems and letters form a separately reported natural-length track: preserve verse
layout and complete documents; never join unrelated items to manufacture length.
Multiple passages from one work are allowed, with group-aware limits.

Partition targets: 500 training, 100 development, 100 calibration, 150 internal
test and 150 source challenge. Source challenge: 84 bloggers, four author-hosted
novel passages, 12 Today newspaper selections, 30 historical Gutenberg poems and
20 ICIC letters. The poetry challenge includes period shift; ICIC does not supply
20 known independent writers. Grouping overrides exact split arithmetic.

No new genre, geographic, demographic, decade or source-per-genre requirements
are to be added ad hoc. Fill and review agreed cells, replace defects within
those cells, freeze a manifest, and report limitations. Later work may use unused
origin material as a fresh challenge without modifying the frozen study.

## Earlier length-v1 collection versus actual model use

The earlier length-v1 collection contains 552 human bundles and 3,312 generation
request outcomes: 3,286 prose candidates, four non-prose responses and 22 refusals.
532 sets have all six prose counterparts; 35 are quarantined, leaving 497 complete
candidate sets outside quarantine. All remain unapproved for substantive training.

data/usage/length-v1-humans.jsonl records metadata and exact locator chains for
those 552 bundles. data/usage/length-v1-generations.jsonl records all outcomes,
requested/reported model identifiers and private artifact references. An inherited
train split means planned membership, not actual training. Older trained pilots
remain separately identified in data/runs/pilot-history.json.

The new frozen human index is data/collections/fixed-human-1000-v1/human-index.jsonl.
It records actual selection and group-disjoint partitions, not model training.
Earlier generation records require an exact parent-text hash match and the new
frozen grouping before reuse; a shared source document is insufficient.

Training and DGX Spark setup remain paused. See DATA-PROVENANCE.md for the required
excerpt and run records and generated-release format. Published external generated
datasets are described in history/generation/published-dataset-research-2026-12-05.md; they do not
silently replace or enlarge this sample.
