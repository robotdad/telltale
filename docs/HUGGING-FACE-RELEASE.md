# Distributing the Telltale model

To download the weights and run the app, use [QUICKSTART.md](QUICKSTART.md).
This guide is for model maintainers rebuilding, validating and publishing artifacts.

Model repository: [robotdad/telltale-ettin-400m-v1](https://huggingface.co/robotdad/telltale-ettin-400m-v1).
The [model card](../release/huggingface/README.md) describes the completed model,
training/evaluation, hardware, input policy and limitations. It links to the model
repository, bundled inference code, [source project](https://github.com/robotdad/telltale)
and app/agent deployment guides.

## Artifact contents

| File/group | Purpose |
| --- | --- |
| model.safetensors | Full FP32 encoder and direct linear token head |
| config.json, modeling_telltale.py | Exact custom architecture and label mapping |
| tokenizer files | Retained tokenizer IDs and offsets |
| telltale_runtime/, predict.py | Standalone document scores and source-coordinate highlights |
| README.md, telltale.png, telltale.svg | Model card and locally resolvable raster/vector logo |
| LICENSE, LICENSE-ETTIN.txt | MIT notices for original and upstream contributions |
| evaluation.json, parity.json | Numeric diagnostics and exact same-geometry export checks |
| environment.json, requirements.txt, telltale.json | Software versions and inference policy |
| export-manifest.json | File checksums, original checkpoint identity and code provenance |

The model contains 394,783,746 parameters. FP32 weights are 1,579,153,424 bytes,
SHA256 `2ecc9090bb847a10859aea06afde45a84a47e9723a015625a7c362d84016f7e6`.
Training/inference hardware is described as NVIDIA DGX Spark/GB10 with 128GB unified
memory. No personal hosts, user home paths, network endpoints, authentication state,
human text, source-bearing prompts, optimizer state or provider captures belong
in the artifact. A synthetic-text dataset is a separate reviewed release.

## Rebuild and validate

Use the qualified environment described in the card, with locally available source
checkpoint/tokenizer files and an operator-supplied registry. All machine paths are
provided by that private registry, not embedded in this guide.

```bash
python -m prose_detector provenance export-hf export \
  --registry ./private-registry.json --out ./release-staging/model --parity
python -m prose_detector provenance export-hf verify --out ./release-staging/model
```

The exporter refuses overwrites and verifies the original checkpoint hash before
and after conversion. The 172 state tensors, tokenizer IDs/offsets and synthetic
same-batch CUDA/BF16 logits, word evidence and document highlights match the retained
checkpoint. Fresh offline loading is tested without a base-model cache or Hub login.
This does not establish cross-batch/hardware equivalence or add accuracy evidence.

Presentation-only updates may reuse parity only when every inference/weight/tokenizer
file is byte-identical and the numerical policy is unchanged. The new manifest binds
the refreshed card/assets and records the prior manifest hash. Original exports remain
private immutable evidence. No training/GPU rerun is needed for a documentation change.

## Publish a reviewed snapshot

Use a write-capable token with rights to create/write the chosen model repository;
[HF token scopes](https://huggingface.co/docs/hub/security-tokens) describe write and
fine-grained access. Store credentials outside source control. Token values are
never included in commands, model cards, screenshots or reports.

The upload helper is offline plan-only by default:

```bash
python release/huggingface/publish.py --bundle ./release-staging/model \
  --repo-id robotdad/telltale-ettin-400m-v1
```

It verifies the manifest, privacy rules, model card and image files. An explicitly
authorized private upload adds --upload-private; only manifest-listed files are
sent. Existing destinations are refused so partial outcomes are inspected before
retrying. Public visibility is a separate deliberate operation after a fresh
private download/load check. The model card already describes the artifact and
needs no publication-status wording changes.

The model repository includes its inference source, so running it does not depend
on publishing the entire research workspace. Full source/data releases require a
separately reviewed clean tree. Never mirror a private working repository's history.
See PUBLICATION-PRIVACY.md for the export boundary and checks.
