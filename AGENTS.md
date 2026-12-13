# Working on Telltale (prose-detector)

Read README.md first. For installation, inference or deployment, follow
docs/QUICKSTART.md and docs/AGENT-DEPLOYMENT.md. Download the trained model;
do not acquire a corpus, generate text or train merely to run the app.
For research/data changes, read docs/SOURCE-MAP.md, docs/DATA-PROVENANCE.md and
docs/REPRODUCING.md. docs/RELEASE-REVIEW.md records publication preparation.
Use `python -m prose_detector GROUP COMMAND`; new code belongs in the package,
not root-level one-off scripts. The work record records completed experiments.

Describe Telltale as an experimental research/education tool trained and evaluated
on limited data. Keep the research-use notice prominent in README, model card and
app. Do not promise production-grade accuracy, zero human false flags or reliable
authorship proof. Do not position judgments for grading/discipline, misconduct,
literary authentication or other formal decisions about people or their work.

## Brand

The project and user-facing app are Telltale. Use assets/brand/telltale/ SVGs,
with all four paragraph lines aligned on the left. Serving copies live in
prose_detector/backend/web/. New reports and current guidance use Telltale.
Keep prose_detector package/CLI, prose-detector machine paths, schema IDs and
versioned historical experiment/collection names for compatibility. User authorized
app/site branding and deployment; no route/auth/model change is implied.

## Current state and authority

- Telltale v1.1 is the released default and baseline; v1.0 remains comparison/rollback.
  docs/MODEL-VERSIONS.md and prose_detector/backend/releases.json are authoritative.
  Use actual pinned published bundles, with the first --model-dir as default.
- Original controls, Ettin A/B/C and Gemma comparisons are complete. Historical app
  checkpoint is encoder-ettin-mixed-v3-c-epoch-1, cutoff 0.999836535297546.
  docs/ETTIN-C-EXECUTION.md and data/experiments/ettin-mixed-v3-c/ define C;
  docs/DEPLOYMENT.md and configs/detector_frontend_registry.json define serving.
- The user authorized repository review, cleanup and reproducibility preparation,
  including clean public copies of source-bearing reports and coordinated public
  release of the reviewed source, model and GitHub Pages site once the site is ready.
  No new paid collection, training, model promotion or live app deployment follows
  from publication. Do not change the live app for documentation.
- Preserve frozen source/config/code hashes and retained checkpoints. Do not
  rewrite old registries or repin them to modern adapters. New behavior needs
  separate versioned evidence. Keep unrelated dirty/background-run metadata intact.
- No model inference precision/padding changes, new calibration, sentence smoothing,
  ensemble, mechanistic interpretation or short-text verdict policy are authorized.
  The backend audit established batch-sensitive scores/highlights, not a remedy.
  Scores are uncalibrated; coverage is not authorship probability.
- Use routine reversible authority within the requested task. Do not ask again
  for already authorized work. Do not watch detached jobs for hours or duplicate
  their workers. Consult Infra Manager for machine administration/capacity work;
  local product work does not confer remote administration authority.

## Data and experiment constraints

- fixed-human-1000-v1 and mixed-human-600-v1.1 are immutable. Do not resample,
  replace, append or reassign their partitions. Record defects against the version.
  Verify retained artifacts read-only. Report actual records, not a new account
  of prior chat; open the repository record in the document panel when requested.
- Upstream discovery expands the saved local library; all training/dev/test
  extracts come from that library. Keep original files, source coordinates,
  hashes, transforms, author/work/leakage groups and inherited splits.
- All length views/counterparts/anchor siblings stay with their parent split.
  Planned membership is not proof of training use. Experiment manifests record use.
- Majority postwar; pre-1945 is allowed. No new genre/source/diversity quotas ad hoc.
  Gutenberg spans multiple genres. Toast/unresolved rights, Internet Archive OCR
  intake/repair and CoAuthor remain excluded; do not reopen them unprompted.
- Six current generators: gpt-6.2-sol, gpt-6.1-terra, gpt-6-luna,
  claude-opus-5-5, claude-sonnet-5-5, claude-haiku-5-5. Historical cohorts remain
  diagnostics only, even though the original generated freeze contains nine models.
  Astra/Fable are excluded. Do not reopen model selection during release prep.
- Independent complete-work briefs request no word/token/paragraph counts and no
  AI style; no continuations or fidelity/style rerolls. Existing 800-brief bank
  and supplements are frozen. Current records, templates, limits and provenance
  are in docs/GENERATION-RECORD.md, docs/MIXED-COLLECTION-PLAN.md and configs/.
- Preserve every return/attempt. Mixed length retries were capped at three total
  attempts/case, with later no-more-generation closeout for poetry/correspondence.
  Never reroll copying, fidelity or detector scores. Preserve cancellation and
  ambiguous-start reconciliation before any fallback, without duplicate spending.
- Unresolved copying candidates stay quarantined from hard AI labels and release.
  Training preflight excluded 504 cases. A diagnostic score is not copying clearance.
- Any local-model task requires explicit agreement on that specific task. Do not
  revive the retired Qwen9B helper. Jev handled bulk form review; no general-purpose
  full-corpus LLM review follows from this task. Keep fidelity diagnostic only.

## Private storage and publication

Human originals/excerpts, source-bearing prompts/reports, raw provider logs,
research PDFs (including arXiv), feature/word-score caches, token labels and model
weights stay outside Git: ignored local-data/ or the established external study.
Do not move installed runtimes/models or the retained read-only source library.
Keep existing storage reserves (26GiB study / 2GiB corpus / 200GiB free).
Read/write saved text as UTF-8 explicitly; never repair provider text silently.
Never display credentials. Existing credential resolution uses process env,
Windows user env, then .env fallback; no key changes under release preparation.

Publication can include code, methods, source references and reviewed synthetic
outputs/models. Never publish human text or full mixed/source-bearing prompts.
Use fresh clean reports from metrics rather than redacting or shipping private
reports. AI spans need a copying review even if generated by a provider. Publish
human source references, exact coordinates/hashes and reconstruction scripts.
Exact requested model ID plus saved request/response is sufficient provenance;
returned IDs are optional. Preserve unknown settings; never invent backend identity.
Legacy incomplete-provenance data stays private and outside primary/release sets.

Release tools stage locally and do not publish. Review a clean allowlisted tree;
never mirror this local Git history or bulk-export data/docs. User selected MIT for Telltale original code and model contributions on 7 December 2026.
Preserve upstream notices; human sources/papers are not relicensed. Dataset publication
remains separate.
Reality Check may inspect synthetic fixtures and metadata only; automatic review
previously declined exposing the private corpus to its additional Codex verifier.
Do not bypass that boundary. Keep its screenshots and source-bearing reports private.

## Source, model and website release

The user explicitly authorized public release of the reviewed GitHub source,
Hugging Face model and GitHub Pages site once the site is ready. Preserve the
allowlisted distribution with its independent Git history; never push this working
repository's raw history. Publish only site/ on the gh-pages branch. docs/PAGES.md
records preview and deployment. The static site performs no inference or text upload.

Publication privacy excludes personal host names, internal network domains/IPs,
user home/workspace paths, authentication state and private service inventories.
Hardware may be described as NVIDIA DGX Spark/GB10 with 128GB unified memory and
qualified software versions. Private operator notes and deny rules stay outside Git.
Scan candidate distributions before uploading; a failed export has no final manifest.
Human originals, full mixed text and unreviewed synthetic responses remain private.
Public release does not expand the separate data-publication boundary.

The model card and landing page lead with limited-data research/education limits.
No formal grading, discipline, misconduct, literary authentication or other decisions
about people or work are intended uses. Do not promise production accuracy or
calibrated authorship probabilities. Scientific records retain original identities.

Consumer deployment uses docs/QUICKSTART.md and docs/AGENT-DEPLOYMENT.md with
backend api --model-dir, preserving the bundled scoring policy. A fresh DGX Spark
install and real GPU/browser check passed; matching Python development headers
are required for first-use Triton compilation. See docs/public/FRESH-DEPLOYMENT.md.
The quickstart pins the original verified inference revision. Documentation-only
model-card updates preserve all inference, weight and tokenizer bytes. The existing
private application is not replaced by publishing source, weights or a static site.

Public release completed: https://robotdad.github.io/telltale/ introduces the project;
robotdad/telltale and robotdad/telltale-ettin-400m-v1 are public. Anonymous source,
model metadata and pinned-weight access passed. Keep the reviewed public boundary
and use docs/PAGES.md for static updates. data/releases/telltale-public-v1/ records
release checks. Model inference is unchanged; private corpora, operator data and
the existing detector service were not made public by this release.

The user subsequently authorized the private app's research-caveat deployment.
It is verified as presentation-only: HTML/CSS changed, backend/model/configuration
and cutoff retained, ten HTTP and ten uncached checks identical, anonymous denial
preserved. See docs/DEPLOYMENT.md and data/releases/private-app-research-caveats-v1/.
The user authorized a coverage-based result summary and expandable Details in the
private app. Preserve raw API flags, detector, cutoff and inputs. Work locally while
changes are in progress. Do not push or publish interim discussion, notes or changes.
Push completed changes only when the work is finished and ready for release. Keep
working notes in ignored local storage; do not create replacement review documents.
