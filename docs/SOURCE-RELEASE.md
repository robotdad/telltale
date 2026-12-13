# Telltale source distribution

The source repository is [robotdad/telltale](https://github.com/robotdad/telltale).
The weights and standalone inference runtime are distributed separately at
[robotdad/telltale-ettin-400m-v1](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1).
The [project website](https://robotdad.github.io/telltale/) introduces the detector
and links to model downloads, app setup and research-use limits.

## Included

The package contains acquisition, generation, reconstruction, training, evaluation,
API, frontend and model-export implementations, with tests. Independent generation
briefs and prompt templates are included. Frozen collection indices contain source
references, coordinates, hashes and splits, rather than human bodies. Clean numeric
results, training methodology and licensing accompany the code.

SOURCE-MANIFEST.json records each exported file's original and distribution hashes.
Files marked publication_view have site details replaced with generic example paths.
Those copies do not supersede the original hash-pinned scientific evidence.
Where a metadata hash link names a changed publication view, the original digest
is retained in an original_ field alongside the distribution digest.
The distribution starts with new Git history; private operational history is excluded.

## Kept outside the distribution

Human originals/excerpts, full mixed documents and source-bearing prompts, generated
response bodies pending copying/provenance review, papers, private reports, caches,
credentials, host-specific deployment files and raw job receipts are not included.
Older operational notes and duplicated prediction/error dumps remain private.
References to those records in methodology describe retained study evidence;
they are not files promised by this distribution. Publication of reviewed synthetic
works and mixed AI spans is a separate data release.

## Reproduction limits

The model download has passed pinned integrity and isolated offline synthetic
inference verification. Use its bundled requirements and runtime for inference;
the source package's legacy encoder extra is not the qualified final runtime.
The source contains the training and corpus tools, but a fresh end-to-end training
replay still requires permitted upstream source acquisition, the reviewed synthetic
parent-work release, reconstructed private fixtures, and operator path configuration.
Generic /local/telltale paths in historical runners/registries are examples to
configure, not a fresh-machine installer. They must not be launched blindly.
No new training, paid generation, calibration or model behavior change accompanied
the source export. Existing model/checkpoint IDs, cutoffs and numerical policy remain.

Offline checks requiring no provider credits or GPU:

```
python -m pip install -e .
python -m prose_detector --help
python -m prose_detector corpus verify-collection-record
python -m unittest tests.test_release_data tests.test_generated_export tests.test_publication_privacy tests.test_project_layout
node --test tests/test_frontend.js
```

The full historical test catalog includes tests needing omitted run metadata or
private reconstructed inputs. Those are not part of the portable offline check set.
See REPRODUCING.md for source reconstruction and independent-vs-exact generation.
