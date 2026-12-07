# Brief source documents

**800 authored and approved briefs in 38 canonical Markdown documents.**
The complete bank passed the recorded coverage and duplicate review. Generation is running.
Current plan and live execution status: [Generation record](../../../../docs/GENERATION-RECORD.md).

| Category | Briefs | Batch documents |
| --- | ---: | --- |
| fiction | 200 | [01](fiction/batch-01.md), [02](fiction/batch-02.md), [03](fiction/batch-03.md), [04](fiction/batch-04.md), [05](fiction/batch-05.md), [06](fiction/batch-06.md), [07](fiction/batch-07.md), [08](fiction/batch-08.md), [09](fiction/batch-09.md) |
| essays reviews memoir personal narrative | 200 | [01](essays_reviews_memoir_personal_narrative/batch-01.md), [02](essays_reviews_memoir_personal_narrative/batch-02.md), [03](essays_reviews_memoir_personal_narrative/batch-03.md), [04](essays_reviews_memoir_personal_narrative/batch-04.md), [05](essays_reviews_memoir_personal_narrative/batch-05.md), [06](essays_reviews_memoir_personal_narrative/batch-06.md), [07](essays_reviews_memoir_personal_narrative/batch-07.md), [08](essays_reviews_memoir_personal_narrative/batch-08.md), [09](essays_reviews_memoir_personal_narrative/batch-09.md) |
| journalism reportage | 125 | [01](journalism_reportage/batch-01.md), [02](journalism_reportage/batch-02.md), [03](journalism_reportage/batch-03.md), [04](journalism_reportage/batch-04.md), [05](journalism_reportage/batch-05.md), [06](journalism_reportage/batch-06.md) |
| expository | 75 | [01](expository/batch-01.md), [02](expository/batch-02.md), [03](expository/batch-03.md), [04](expository/batch-04.md) |
| poetry | 100 | [01](poetry/batch-01.md), [02](poetry/batch-02.md), [03](poetry/batch-03.md), [04](poetry/batch-04.md), [05](poetry/batch-05.md) |
| correspondence | 100 | [01](correspondence/batch-01.md), [02](correspondence/batch-02.md), [03](correspondence/batch-03.md), [04](correspondence/batch-04.md), [05](correspondence/batch-05.md) |

## Canonical API inputs

Each entry has a JSON brief metadata block followed by the complete prompt block. Only the latter is sent to a model; no runtime wrapper or metadata is added. All prompts request complete works with no word-count target.

```powershell
python -m prose_detector generation compile-briefs --require-complete
```

The offline compiler validates IDs, splits, review status and exact prompt hashes. Editing an approved prompt invalidates its approval; the batch runner also checks frozen document hashes. Requests snapshot the exact prompt and model. The scripts do not use the private authoring working file as a runtime prompt source.

## Review evidence

[Coverage and duplicate audit](../../../../data/generation-plan/representative-v2/brief-bank-audit.json) includes per-category subject tags, subforms, audiences and the highest-ranked lexical similarity pairs. Review was by Codex as direct author/reviewer, not an independent evaluation or a helper-model call. Two repeated-subject briefs were diversified; shared broad subjects and writing forms are not counted as duplicate requests.

[Bank freeze](../../../../data/generation-plan/representative-v2/brief-bank-freeze.json) binds all 800 prompt hashes and source documents. The earlier 12-preview prompt hashes were preserved unchanged.
