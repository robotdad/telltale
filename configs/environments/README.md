# Environment records

These records describe different environments, not an interchangeable lockfile.

| Record | Scope | Status |
| --- | --- | --- |
| root uv.lock and pyproject encoder extra | Early local pilot | Not a qualified install for the completed DGX Spark study |
| requirements-neural.lock.txt | Later local neural plumbing snapshot | Not a DGX Spark training/serving lock |
| docs/DEPLOYMENT.md and backend audit receipts | Observed private DGX Spark runtime | Torch 2.14.1+cu130 / Transformers 5.14.1; full portable lock still needed |

The old encoder extra constrains Transformers below 5, conflicting with observed
DGX Spark serving. Do not install it to reproduce the final result. No existing shared
runtime was modified during release preparation. A full environment export must
be reviewed for credentials, internal URLs and platform-specific paths, then split
into a qualified Linux GPU lock and minimal CPU metadata/test dependencies.
A root lock refresh alone would not reproduce the original GPU numerics. Record
Python/CUDA/driver, tokenizer/model revisions, BF16 precision and window batching.
