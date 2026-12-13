# Agent runbook: install and serve Telltale

Keep the research/education notice visible. Do not present model judgments as
authorship proof or for grading, discipline, literary authentication or other formal
decisions. Limited study results are not a production-accuracy guarantee.

Use this runbook when asked to install, run or deploy the app. The default task is
inference with the published model, not study reproduction. Follow QUICKSTART.md
and DEPLOYMENT.md. Do not run acquisition, generation, training, calibration or
historical supervisors to make the app work.

1. Establish the requested destination, access method and platform from available
   context. Check Python, matching development headers, a C compiler, NVIDIA driver,
   CUDA and BF16 support read-only. Reuse
   existing authorization for routine isolated installation. Do not replace shared
   environments, GPU drivers, running services or existing checkpoints.
2. Clone the source and create a dedicated Python 3.12 environment. Use the model
   link and pinned revision in QUICKSTART.md. While private, use existing read
   credentials or ask for access without requesting token values in chat. Never
   commit credentials, host inventories, actual deployment URLs or home paths.
3. Download into ignored local-data/ or an operator-selected external model directory.
   Install the downloaded requirements in the isolated environment and run the
   CUDA/BF16 check. Stop on incompatible wheels; report the incompatibility rather
   than substituting an unqualified runtime or precision.
4. Run `backend api models --model-dir ...` to verify payload hashes and model
   identity. Serve with `backend api serve --model-dir ...`. This uses the bundled
   scoring runtime and original cutoff; no experiment registry or human corpus is
   needed. Do not repoint old training registries at the safe-format weights.
5. Check `/health`, `/ready`, `/v1/models` and actual analysis of a permitted synthetic
   passage of at least 200 words. Confirm a scored result, the exact model ID and
   normal highlight/text rendering. Report unsupported, busy or failed analysis
   honestly; HTTP 200 on health is not evidence that the model works. Do not upload
   user text to external checking agents/services without authorization.
6. For remote use, prefer an SSH tunnel unless shared hosting was requested. For
   shared hosting, retain loopback binding and use an authenticated TLS reverse
   proxy with an exact allowed origin. Never remove auth to make a test pass. Add
   persistence, routing and DNS only within deployment authority and existing infra
   ownership. Keep machine-specific configuration outside the repository.
7. Record the source commit, model revision, manifest/checkpoint identity, qualified
   environment, checks actually run and their limits. Store operational paths and
   service configuration privately. Retain a rollback path when updating a service.
   Report the URL/tunnel instructions to the owner without publishing private infra.

Acceptance is the owner opening the app and obtaining a supported analysis from
the pinned model. Do not claim a fresh GPU deployment was tested if only help,
metadata, mock-adapter HTTP or source tests were run. Starting a local service does
not authorize making the source/model public or publishing a network endpoint.

Current baseline: Telltale v1.1. Pin both bundles using MODEL-VERSIONS.md.
Repeat --model-dir for comparison, newest/default first. Verify startup selection
in the real browser, both reported versions/cutoffs and numerical parity; never
substitute experimental checkpoints for published safe-format bundles.
