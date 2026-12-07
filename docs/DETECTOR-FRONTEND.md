# Telltale writing laboratory

A research-use notice appears above the input/result panels. Training and evaluation
used limited data; outputs are not authorship proof or a basis for grading, discipline,
literary authentication or other formal decisions. The notice changes presentation
only, without changing scores, cutoffs or highlights.

The completed backend/API/UI audit (retained study record; outside this distribution)
records the current fixes and evidence. Editing text or settings invalidates prior
results. Starting work hides the prior judgement and locks controls; failures keep
their error visible and retries work. Exploratory short text reports actual scope.
Downloads include resolved API settings and were verified saving to disk. None of
these changes changes the trained detector, its cutoff or coverage-label defaults.

The first frontend is implemented in `prose_detector/backend/web/`. It is served
by the same loopback process as `/v1/models` and `/v1/analyze`, without a separate
JavaScript build, CDN, external fonts, analytics or hosted model calls. See [deployment](DEPLOYMENT.md) for operator-configured serving. Private deployment
receipts and access-system configuration are excluded from publication.

## Behavior

Paste text or open/drop a UTF-8 `.txt`/`.md` file. C is the default checkpoint when
present in the registry. Additional versioned checkpoints are selected explicitly
and compared in separate result tabs. The frontend registry includes C, B and A
at their recorded prose-focused operating points, plus the original Ettin/Gemma
200-word heads at their original 0.5 cutoffs. These are independent experiments,
not an ensemble or a changed global detector default. Exact IDs remain visible.

The main readout summarizes highlighted-character coverage as no, low, some or
widespread AI-like evidence. With default boundaries, low means at least 90%
unmarked and widespread means at least 80% marked. These are coverage summaries,
not authorship probabilities. Optional custom document-policy boundaries also
control the summary. Unsupported or incomplete analysis receives no document verdict.

Collapsed Details contains model/version, raw maximum score, cutoff, raw
any-evidence flag, coverage and scope. Text with exact highlights is visible below
Details by default when highlights exist; the text panel is omitted otherwise. Unicode/UTF-16 offsets preserve emoji,
combining marks and text layout. Source text is inserted as text nodes, never
interpreted as HTML or Markdown. The response is associated with its submitted
text snapshot; editing the input marks previous results stale.

Advanced settings expose window size, prose/verse boundaries, explicit exploratory
short-text handling, primary-model evidence cutoff and optional document-label
coverage thresholds. Evidence overrides are request-local through
`evidence_cutoffs: {"checkpoint-id": value}`; comparison checkpoints retain their
saved operating points. They do not mutate registry entries or cached raw scores.
Document labels default off. Missing/unsupported results never appear clean.

There is no automatic browser or source-body storage. Download analysis explicitly
exports the submitted text and full result to the user's downloads folder. Keep
those files private. The UI labels this behavior; analysis responses don't echo
source bodies and request-body logging is disabled. Optional server caches contain
private scores/features and hashes, not source bodies. The displayed fractions and
scores are not calibrated authorship probabilities.

## Run

With this checkout on `PYTHONPATH` and an operator-supplied checkpoint registry:

```sh
python -m prose_detector backend api serve --registry ./private-registry.json --cache ./private-state/scores.sqlite --host 127.0.0.1 --port ASSIGNED_LOOPBACK_PORT --allowed-origin https://ASSIGNED_APP_ORIGIN
```

The origin is an exact scheme/hostname/port without a trailing slash. Repeat
`--allowed-origin` only for explicitly authorized additional origins. Assets and
API calls use relative same-origin URLs. No CORS is enabled. An operator-assigned
dedicated origin at `/` is the intended proxy shape. The CLI remains loopback-only.
No checkpoint download, dependency upgrade or other service shutdown is part of
startup. Package data includes the static assets for installed distributions.
The cache option creates the app's state directory; its Gemma feature cache is
in that same directory. This registry does not write into the earlier experiment's
feature database. The deployment owner must provision this private state path
with the service account's access restrictions.

`/health` is cheap liveness. `/ready` reports idle/busy, configured-model count
and the currently loaded model ID; before first inference it does not claim model
loading was verified. One analysis is admitted at a time; another receives 503
instead of queuing GPU work. Up to eight HTTP workers permit liveness/static
requests during inference, with bounded socket waits and explicit body limits.
No automatic inference retry occurs after errors or browser disconnect. An
accepted inference continues on disconnect; graceful server close waits for active
handlers. Process termination behavior must be integrated by the service owner.

JSON content type and browser Origin/Host are checked. Every asset and API path
still requires the edge's real access control: this application has no login of
its own. Static paths are allowlisted, responses are no-store, and CSP disallows
external scripts/assets and framing. This is a private research service, not an
internet-facing standalone server.

## Validation

30 Python tests passed across frontend/HTTP, backend, document policy and token
localization. Three Node tests passed for Unicode highlight reconstruction,
rejection of invalid/overlapping offsets, empty text and literal HTML-like input.
HTTP tests exercise traversal denial, host/origin/content-type rejection before
inference, concurrent admission and liveness, request-specific cutoff cache reuse,
and registry immutability. Existing policy tests cover inclusive label boundaries,
unsupported/partial coverage, same Python/HTTP behavior and metadata-only replay.

Edge browser checked the empty state, submission, exact text display (including
emoji and a literal script tag), highlight rendering, evidence cutoff override
and opt-in document-label controls against an explicitly named synthetic fixture
adapter. Fixture results are **not detector evidence**. No real model was loaded
for this browser check. The preview process is temporary and is stopped after QA.
File loading and drag/drop code exists; file chooser/drop and multi-model tabs
have not yet been exercised in the browser. Final DGX Spark qualification needs actual
C inference, model-switch latency and memory observations; do not describe that
as already completed by CPU/UI tests.

## Deployment configuration

Configure the registry, loopback port, exact allowed HTTPS origin and any private
cache directory for the target installation. Keep authentication and private service
configuration outside the source release. Use the model's standalone runtime for a
portable single-checkpoint server; see DEPLOYMENT.md. Historical operation records
are private and do not define a public host or gateway.
