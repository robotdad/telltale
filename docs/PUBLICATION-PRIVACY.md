# Publication privacy

Public material describes the experiment and the artifact. Personal host names,
internal DNS/IPs, user/workspace paths, authentication state, service inventories
and operator commands belong only in private operations. NVIDIA DGX Spark/GB10,
128GB unified memory, CPU/GPU characteristics and qualified software versions are
appropriate scientific hardware descriptions.

The working study repository contains original hash-pinned records and historical
machine-specific runners. Those are not an approved public source tree. Preserve
original evidence privately and publish reviewed copies or portable replacements;
do not rewrite scientific history to make a privacy scan pass. Raw Git history is
not the publication unit. Full source release remains subject to a clean-tree review.

Model exports and the upload planner reject personal home paths, internal domains/
addresses and credential literals. Private host-name deny rules can be supplied
from an ignored JSON file or TELLTALE_PUBLICATION_RULES; the names themselves never
belong in the public rule source. Findings contain category/path/line only, never
matched content. Tokenizer vocabulary and binary weights are verified by hash rather
than interpreted as infrastructure prose.

```bash
python -m prose_detector provenance publication-privacy \
  --root ./release-staging/model --model-card \
  --private-rules ./local-data/publication-privacy/rules.json
```

Cards use completed-artifact language, stable repository URLs and image files bundled
beside README.md. The PNG is the Markdown fallback; the SVG remains the editable
vector master. Image targets are checked locally before staging. Operator release
status and credential instructions are not model-card content.

A clean model bundle does not clear all source-history or old reports for publication.
The scientific model/runtime can be released independently while old collection/
training operations are made portable. No automated scan replaces the explicit
file allowlist, source-body boundary and copying review.
