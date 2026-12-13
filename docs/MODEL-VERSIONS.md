# Telltale model versions

Telltale v1.1 is the current default and research baseline. v1.0 remains available
for comparison and rollback. Model versions identify weights, tokenizer, runtime,
configuration and cutoff together; historical technical IDs are preserved.

| Version | Model ID | Fixed cutoff | Immutable weights and runtime |
|---|---|---:|---|
| v1.1 | encoder-ettin-expanded-control-epoch-3 | 0.9998977001452742 | [Hugging Face snapshot](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1/tree/5961a44acf77031b58b6c84d23c03c241addae63) |
| v1.0 | encoder-ettin-mixed-v3-c-epoch-1 | 0.999836535297546 | [Hugging Face snapshot](https://huggingface.co/robotdad/telltale-ettin-400m-v1/tree/1277091b95fb18f0dabdd11662f986f451a5f887) |

Contemporary magazine articles and business correspondence can produce long false highlights; compression-style AI edits are detected less often than with v1.0. Scores and coverage measure detector evidence, not authorship probabilities, and the evaluation remains limited.

The fixed 200-word serving comparison found 5/1,712 fresh supported human inputs
flagged by v1.1 versus 54/1,712 by v1.0; this reflects the selected source mix.
On the separate Human Detectors article panel, counts were 32/150 and 30/150.
The previously inspected compression probe detected 16/130 versus 27/130.
These are any-evidence flags, not whole-document AI judgments; unsupported
inputs are excluded from denominators. Numeric population/support details are
in [evaluation-v1.1.json](../release/huggingface/evaluation-v1.1.json).

## Identity and reproducibility

[The machine-readable release catalog](../prose_detector/backend/releases.json)
pins every bundle file, manifest, source-checkpoint identity and Hub revision.
The v1.1 export verifies identical tensor values, tokenizer IDs/offsets and
same-geometry synthetic inference against the retained epoch-3 checkpoint.
No cutoff, precision, normalization or highlight rule was retuned for release.
The two versions use the qualified CUDA/BF16 operating point; numerical parity
does not establish hardware/batch independence. Human corpora and private
experiment records are not redistributed.

Use the [quickstart](QUICKSTART.md) to run one or both published bundles.
