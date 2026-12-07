# Serving Telltale

Start with [QUICKSTART.md](QUICKSTART.md) to download the weights and run the app.
Agents should use [AGENT-DEPLOYMENT.md](AGENT-DEPLOYMENT.md). No study corpus,
training run or experiment registry is needed for the downloaded model.

Telltale runs on a CUDA-capable machine using the downloaded model's standalone
runtime. Training and inference qualification used an NVIDIA DGX Spark with an
NVIDIA GB10 Grace Blackwell Superchip and128GB unified memory. Other hardware and
precision choices require their own numerical qualification.

Private service manifests, hosts, network routes and operational receipts are
operator data and are excluded from public source releases. Paths and addresses
below are examples chosen by the operator, not records of a particular deployment.

## Run the document API

After the quickstart installation, the supported launcher serves the web app and
API together, verifies the downloaded payload, and imports its standalone runtime:

```bash
python -m prose_detector backend api serve \
  --model-dir local-data/models/telltale-v1 --port 8080
```

For a shared site behind an authenticated TLS reverse proxy, supply the site's exact
origin. This is an example domain; use the operator's own origin:

```bash
python -m prose_detector backend api serve \
  --model-dir local-data/models/telltale-v1 --port 8080 \
  --allowed-origin https://detector.example.org
```

Keep the reverse proxy on the serving machine or provide a protected route to its
loopback listener. Configure a private service manager to run that command under
an unprivileged operator account, with the checkout as its working directory and
the isolated environment's Python executable. Restart on failure and retain the
previous source/model revision for rollback. Service names, users and paths are
operator choices; this repository supplies no personal-machine service profile.

For embedded Python use, make the downloaded model directory importable:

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

## Verified presentation-only update

The private application received the research-use HTML/CSS notice without replacing
its backend or model. A composite release retained the prior application files,
service configuration, private registry, checkpoint and numerical policy, and
recorded the separate source revision for the two presentation files. Its prior
release remains available for rollback.

Ten API cases matched exactly before and after. The same ten also matched in fresh
uncached inference, and a new cold-service request loaded and scored successfully.
Authenticated browser checks verified the notice, text input and highlights.
Anonymous requests to the app and API were denied. The
[metadata-only receipt](../data/releases/private-app-research-caveats-v1/verification.json)
records component hashes and verification, without operational paths or input text.
The current any-evidence headline was preserved; the
[reporting review](RESULT-PRESENTATION-REVIEW.md) describes its sparse-signal problem
and a proposed summary/details split, which is not yet implemented.

## Python development headers on a shared host

The initial PyTorch/Triton kernel compilation needs a C compiler and matching
Python development headers even when the CUDA check passes. A normal Ubuntu
installation supplies these with `python3.12-dev` and `build-essential`. Obtain
operator agreement before changing system packages on a shared machine.

For an existing Ubuntu Python 3.12 and compiler, the headers can instead be
downloaded from that machine's configured distribution repositories and extracted
privately. This changes no installed system package:

```bash
mkdir -p local-data/python-dev-headers
cd local-data/python-dev-headers
apt-get download libpython3.12-dev
dpkg-deb -x libpython3.12-dev_*.deb prefix
cd ../..
export C_INCLUDE_PATH="$PWD/local-data/python-dev-headers/prefix/usr/include/python3.12:$PWD/local-data/python-dev-headers/prefix/usr/include${C_INCLUDE_PATH:+:$C_INCLUDE_PATH}"
```

Keep that environment variable on the serving process and when using `predict.py`.
Match the headers to the selected interpreter and distribution; this option is
not a general cross-platform package recipe. If your compiler or distribution
cannot supply them, resolve that prerequisite with the operator. Do not disable
optimized kernels or change model precision to hide a compilation failure.
