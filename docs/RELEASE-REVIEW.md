# Telltale release review

The model distribution includes exact safe-format weights, tokenizer, custom head,
standalone inference code, MIT notices, clean numeric evaluation and integrity/parity
records. The [model card](../release/huggingface/README.md) describes the completed
artifact, not preparation history. Credential and upload state are private operations.

## Publication boundaries

| Material | Treatment |
| --- | --- |
| Model/inference code | Reviewed files, exact hashes, original checkpoint identity and MIT notices |
| Hardware/software | Generic NVIDIA DGX Spark/GB10 characteristics and qualified library versions |
| Human text and mixed human context | Private; publish references/coordinates/transforms rather than bodies |
| Synthetic text/AI spans | Separate reviewed provenance/copying release |
| Source-bearing reports | Private originals; new clean public reports from numeric results |
| Personal infrastructure and credentials | Private operations only; no hosts, network inventory, user paths or auth state in release copies |
| Frozen historical evidence | Retained unchanged privately; public exports contain reviewed scientific data, not operational payloads |

## Verification

All 172 state tensors are unchanged. Tokenizer IDs/offsets and same-geometry CUDA/BF16
logit/word/document/highlight results match. A fresh subprocess with an empty offline
model cache loads the standalone bundle and reproduces the retained 200-word score.
The qualified hardware is a DGX Spark, not a dependency on any particular server.

The original human public-record verifier passes; read-only reconstruction verifies
1,000 original human units, 600 new anchors, and 9,000 generated units/21, 600 views.
These checks use retained permitted artifacts, not a fresh upstream availability test.
Full independent training replay still needs portable training/packing paths and
separately reviewed data-provenance/reconstruction bundles. Existing historical
runners and operational receipts are not automatically public because Git tracks them.

The repository-wide privacy inventory found 104 tracked files with infrastructure
references before cleanup. Detailed matches and original operator documents stay
private. Current publication materials are checked with publication-privacy; old
hardware-specific runners, deployment profiles and immutable receipts remain outside
public source copies. Do not push/mirror this working repository's raw history.

See [privacy policy](PUBLICATION-PRIVACY.md), [model distribution](HUGGING-FACE-RELEASE.md),
[reproduction](REPRODUCING.md) and [source map](SOURCE-MAP.md).
