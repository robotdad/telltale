# Telltale work record

This public-facing record summarizes the scientific and product state. Detailed
private operation history, host configuration and credentials are retained separately.
Historical frozen manifests remain evidence of their original experiments; public
copies do not republish machine configuration or source-bearing reports.

| Stage | Recorded outcome |
| --- | --- |
| Human collection | fixed-human-1000-v1 frozen; mixed-human-600-v1.1 separately frozen; original membership unchanged |
| Generated collection | Independent complete works and human-context append/prepend/infill material retained with exact requested-model provenance |
| Baselines | CPU controls, original Ettin and Gemma comparisons completed |
| Mixed training | A/B/C completed; C epoch 1 selected using development-only rules |
| Current operating point | encoder-ettin-mixed-v3-c-epoch-1, cutoff 0.999836535297546; uncalibrated evidence |
| App/backend | Versioned independent model adapters, document scoring, exact highlights, SVG identity and branded exports |
| Backend audit | 492 private documents checked; batch/padding-sensitive scores/highlights identified without headline changes |
| Reproduction tooling | 1,000 original human units, 600 expansion anchors and 9,000 generated units/21, 600 views reconstructed against retained hashes |
| Model export | 394,783,746-parameter FP32 safetensors with 172 identical tensors; tokenizer/logit/word/document/highlight parity and fresh offline load verified |
| License | MIT selected for Telltale contributions; upstream MIT notice preserved; source-corpus/library terms remain separate |
| Publication privacy | Personal infrastructure stays private; cards use generic DGX Spark hardware characteristics, repository links and bundled images |

The current [model card](../release/huggingface/README.md),
[clean results](public/C-RESULTS.md), [reproduction guide](REPRODUCING.md) and
[publication boundaries](PUBLICATION-PRIVACY.md) describe the result. Source-bearing
reports are not public artifacts; clean reports are generated from metrics and IDs.
No new training, calibration or model promotion follows from release preparation.

## Publication-material cleanup

The model card uses completed-artifact wording, canonical model/code links and a
240px PNG wordmark with its SVG master. Only generic DGX Spark hardware/software
characteristics appear. Current publication-facing guides and reports pass the
privacy check; original detailed operations remain private. The upload planner
also rejects infrastructure references, missing images and prospective card text.
A presentation-only bundle refresh preserves every inference/weight/tokenizer file
and numerical policy; existing parity remains bound to those exact hashes. The
[verification record](../data/releases/telltale-ettin-400m-v1-rc3/verification.json)
contains no operator identity or location. Full historical source/history is not
approved for publication. Consumer hardware estimates are labeled unvalidated.

## Private model delivery verification

The reviewed model artifact was uploaded to robotdad/telltale-ettin-400m-v1 at
revision 92a91f789a1fc8a5aaab340b28bbbc4472d4a29f. Private visibility was verified
before and after a fresh pinned download; anonymous metadata access returned 401.
All 25 payload-file hashes plus the manifest match the reviewed local artifact.
The Hub-generated .gitattributes is separately identified. The downloaded bundle
loads with an empty offline inference cache and no credential in the inference
process, and reproduces the original 200-word synthetic document score and flag.
No private corpus, infrastructure details or credentials were uploaded. These are
delivery/integrity checks, not a fresh model-accuracy experiment. Public visibility
is a separate user decision. The [metadata-only receipt](../data/releases/telltale-ettin-400m-v1-rc3/hub-download-verification.json)
records the checks without operator locations or token information.

## Private source delivery verification

The clean source distribution is privately hosted at https://github.com/robotdad/telltale,
verified at commit 4017613f6dee1e597f098139a8c07ca8fc057c5d. Its independent history
contains two clean commits and none of the working repository's old history.
A fresh ordinary clone verified all 456 tracked files against the distribution
manifest and passed the infrastructure/credential scan. Frozen brief documents
remain byte-identical. Human text, mixed human context, provider response bodies,
private operations and papers were excluded.

The exported tree ran 247 Python checks: 234 passed and 13 were explicitly skipped
for unavailable historical records or optional dependencies. All five frontend
checks passed. Wheel build, isolated installation/CLI and frozen human metadata
verification passed. Windows credential tests now mock the environment mapping
without clearing the native process environment. Distribution checkout attributes
preserve file bytes on Windows and Unix. The model, cutoff and inference policy
were not changed. Reproduction/data-release limits remain in SOURCE-RELEASE.md.

The metadata-only receipt is data/releases/telltale-source-private-v1/verification.json.
The source and model repositories remain private pending the owner's review and
separate authorization to make both public.

## Model-first use and fresh deployment

The README now leads with downloadable weights, app/API use, the quickstart and
agent deployment runbook. The release guide is maintainer documentation. The API
CLI accepts --model-dir instead of requiring an experiment registry; it checks
bundle hashes before importing the retained standalone runtime and leaves model
scoring/cutoffs unchanged. Consumer launcher tests use invented bundles only.
The clean export ran 251 Python checks, with 238 passing and 13 explicit skips.

A fresh private GitHub clone, isolated Python environment, new HF download and
real CUDA/browser analysis were tested on a DGX Spark. The first-use missing-header
failure was retained and the guide corrected with compiler/Python-header requirements.
Extracted distribution headers kept system packages untouched. The original model
score was reproduced exactly, short prose stayed unscored, browser highlights worked,
and the existing service process stayed healthy. Only the temporary server/tunnel
were stopped. docs/public/FRESH-DEPLOYMENT.md and the metadata-only verification
receipt record results; operational logs and machine paths stay private.

The private Hugging Face card now links directly to the app quickstart, source
repository and agent runbook. Documentation-only revision
9efc906ac4d637a16848942b17f900e7de9cfd09 updated README.md and its export manifest;
all inference, weight and tokenizer bytes remain unchanged. Downloaded card/manifest
hashes and weight identity were checked, and private visibility retained. The
quickstart deliberately pins the original inference-tested revision 92a91f789a1fc8a5aaab340b28bbbc4472d4a29f.
The clean receipt is data/releases/telltale-fresh-deployment-v1/hf-card-update.json.

## Research-use limits and repository navigation

README no longer lists deliberately excluded historical or working directories or
local-history release instructions. Its project map describes the distributed tree.
A prominent research/education notice now leads README and the model card, with a
short version above the app's analysis panels and matching user/agent guidance.
Training and evaluation used limited English data; judgments may not generalize,
can falsely flag human writing or miss generated writing, and are not authorship
proof or a production-accuracy guarantee. Formal grading, discipline, misconduct,
literary authentication and other decisions about people/work are outside intended use.

Fifteen focused Python checks and five frontend JavaScript checks passed. A local
browser preview with a test backend verified the notice is visible above both panels.
No model inference or scientific policy changed. The existing deployed service was
not changed by this documentation/presentation update.

HF card revision e8fb5ed81dc4077084e7742dfd780ea93542e1f0 now leads with the
limited-data research/education notice. Only README.md and its integrity manifest
changed; all inference and weight bytes are retained. Downloaded metadata hashes,
weight identity and private visibility were verified. The receipt is
data/releases/telltale-research-use-v1/hf-card-update.json.

## GitHub Pages and public-release authorization

The user authorized making the reviewed source and model public once the landing
page was ready. site/ introduces the experiment, links directly to weights and
app setup, includes copyable download/run commands and an agent task, and keeps
limited-data research-use caveats prominent. The letter with highlights is visibly
an illustration, not a model result. No input, inference endpoint, analytics,
third-party scripts, generated corpus or human text is part of the static site.

Desktop and mobile browser checks covered layout, section navigation, illustration
toggle, snippet tabs, keyboard navigation, copy feedback and asset loading. Mobile
layout had no page-width overflow. JavaScript syntax and local links/anchors passed.
Pages deployment uses only site/ on gh-pages with no additional credential scope.
Current docs no longer require authentication for the intended public downloads.
The existing private detector app and frozen scientific evidence remain unchanged.

## Public release completed

On 7 December 2026 the user-authorized coordinated release made robotdad/telltale
and robotdad/telltale-ettin-400m-v1 public and deployed
https://robotdad.github.io/telltale/ from the static-only gh-pages branch.
The public model-card revision is 1277091b95fb18f0dabdd11662f986f451a5f887;
all inference and weight bytes are unchanged. Anonymous metadata and original
pinned-weight HEAD access passed with the retained weight SHA256.

The clean source main history was scanned before publication: no private findings,
with two reviewed matches belonging to a public dependency version in an old
installation receipt. Original working history was never pushed. The live Pages
HTML, CSS, JavaScript and both SVGs match reviewed source byte-for-byte. Public
browser rendering and console checks passed; user/agent guides, results and license
are anonymously accessible. data/releases/telltale-public-v1/ records delivery and
site checks. Temporary local previews were stopped; no private corpus, operational
configuration or detector service was exposed, and no training/generation occurred.

## Private app research-caveat deployment and sparse-signal review

The user explicitly authorized updating the private app and checking the supplied
passage. A presentation-only composite release replaced only the HTML/CSS notice;
backend, registry, checkpoint, cutoff, runtime, unit and private gateway stayed
unchanged. Ten pre/post API cases and ten fresh uncached cases matched exactly.
A new cold-service inference passed. The authenticated browser displayed the caveat
and the same passage result; anonymous app/API requests returned 401. The previous
release remains available for rollback. No source text was published or admitted
into training. Deployment and numeric diagnostics are in
data/releases/private-app-research-caveats-v1/.

The supplied visible-text input was 364 words over three windows. Five of 2,017
characters crossed the cutoff, displayed as 0.2%. The any-evidence flag was true;
the existing optional 80%/90% coverage rule returned Human, which is not authorship
proof. Both the raw input representations and word-level responses remain private.
The user challenged the categorical headline. Pangram's current document/segment
reporting was reviewed from its 4/4.1 model cards and reporting guide; no user text
was sent there. No headline-policy change was included in this controlled
deployment, and no model recalibration/training occurred.

## Coverage summary and expandable diagnostics

The app summarizes marked coverage as no, low, some or widespread AI-like evidence,
using the existing 80%/90% boundaries or explicit custom policy. Collapsed Details
contains raw scores, cutoff, any-evidence flag, coverage and scope. Highlighted text
is visible below Details when highlights exist; the text panel is omitted otherwise.
Unsupported or incomplete analysis receives no whole-document summary.

Detector code, checkpoint, cutoff, registry and input handling are unchanged.
Sixteen before/after API cases, including two retained human, two AI and two mixed
fixtures, matched exactly apart from timing/cache counters. Fresh inference passed;
anonymous page/API access remained denied. Browser checks verified sparse and zero
highlight cases, collapsed/expanded diagnostics, stale-result invalidation and
unsupported input. Eleven Python and five Node tests passed. The superseded review
document was removed. Private fixtures and operational receipts remain outside Git.
