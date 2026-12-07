# Fresh deployment verification

The trained Hugging Face model was deployed from a fresh GitHub clone into a new
Python environment on an NVIDIA DGX Spark/GB10. The model and package downloads
were new; the existing application environment, weights and caches were not reused.

| Check | Result |
| --- | --- |
| Source | robotdad/telltale, commit da270478a4a6d5e52134dc91e0fd664a8881f1b0 |
| Model | robotdad/telltale-ettin-400m-v1, revision 92a91f789a1fc8a5aaab340b28bbbc4472d4a29f |
| Environment | Linux aarch64, Python 3.12.3, Torch 2.14.1+cu130, Transformers 5.14.1, CUDA 13.0/BF16 |
| Download integrity | All model manifest payloads checked before importing custom runtime |
| HTTP | App assets, health, readiness and model identity available |
| Real GPU analysis | Invented 200-word input scored 0.9999904837483059, exactly matching the retained reference |
| Original cutoff | 0.999836535297546, unchanged |
| Short prose | 75-word input remained unscored, not a human verdict |
| Browser through SSH tunnel | AI detected; 80.8% highlighted characters; 100.0% analyzed coverage; 12 highlighted passages |
| Existing application | Same process remained healthy throughout |
| Cleanup | Only the temporary test process and tunnel were stopped; retained test artifacts remain private |

The first attempt exposed an omitted prerequisite: matching Python development
headers for PyTorch/Triton's first-use C compilation. CUDA availability and model
loading alone did not catch it. The quickstart now states that requirement and
the deployment guide documents both normal distribution packages and a shared-host
option. The trial used official distribution headers extracted privately with
both ordinary and architecture-specific compiler include paths. No system package,
GPU driver, existing environment, weight or inference policy was changed.

After that correction, actual GPU inference and browser rendering passed. The
corrected header setup was tested; a completely new installation on another GPU
or operating system is not established. This is deployment/integrity evidence
using synthetic text, not a new detector accuracy benchmark or a latency guarantee.

The [metadata-only receipt](../../data/releases/telltale-fresh-deployment-v1/verification.json)
records core software versions, model/source versions and acceptance checks.
The full package installation report is retained privately with its digest in the receipt.
Private host names, paths, endpoints, operational logs and credential state are
excluded. This trial ran before public release; it made no visibility changes.

Use [QUICKSTART.md](../QUICKSTART.md) or the [agent runbook](../AGENT-DEPLOYMENT.md)
to deploy the trained model. Research reproduction is a separate workflow.
