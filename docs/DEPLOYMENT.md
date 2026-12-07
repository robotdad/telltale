# Serving Telltale

Telltale runs on a CUDA-capable machine using the downloaded model's standalone
runtime. Training and inference qualification used an NVIDIA DGX Spark with an
NVIDIA GB10 Grace Blackwell Superchip and128GB unified memory. Other hardware and
precision choices require their own numerical qualification.

Private service manifests, hosts, network routes and operational receipts are
operator data and are excluded from public source releases. Paths and addresses
below are examples chosen by the operator, not records of a particular deployment.

## Run the document API

Install the project and the model's qualified dependencies in an isolated environment.
Download a pinned model snapshot and make its telltale_runtime package importable.
For example, with the project and model directories on PYTHONPATH:

```python
from telltale_runtime import load_detector
from prose_detector.backend.http_api import serve

backend = load_detector('./model')
try:
    serve(backend, host='127.0.0.1', port=8080)
finally:
    backend.close()
```

The same process serves the app, SVG logo/favicon and API. Bind the application to
loopback. Configure an authenticated TLS reverse proxy for remote access, with the
operator's exact allowed origin passed to serve. Do not expose a research instance
by removing its existing access controls. Deployment-specific service/user/cache
paths belong in private configuration, not in source or model cards.

Liveness: GET /health. Readiness: GET /ready distinguishes idle/busy, initialized
adapter and resident model. One analysis is admitted at a time; a second receives
503 rather than queuing unbounded GPU work. No automatic input-text logging occurs.
Download analysis saves text/results only through the user's explicit browser action.

## Update and rollback

Record the chosen source commit, model snapshot, file hashes and inference settings.
Verify assets and adapter/checkpoint identity, then test synthetic input and anonymous
access denial where a private gateway is used. Retain the previous known-working
release and state for rollback. Restart only the operator-owned application when
idle; model caches, shared runtimes and unrelated services are outside an app update.

The SVG source and naming rules are in BRAND.md. API/window/highlight semantics are
in DETECTOR-BACKEND.md. Model distribution and versioning are in HUGGING-FACE-RELEASE.md.
Private operation history is retained outside publication copies.
