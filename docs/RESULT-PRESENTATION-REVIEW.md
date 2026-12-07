# Document summaries and sparse evidence

Status: reporting review, not an implemented headline or model-policy change.

## Observed behavior

The default app headline follows the API's any-evidence flag. For the token model,
one word above the saved cutoff is enough. Marked-character coverage measures how
much text was highlighted; it is not a probability of authorship. Analyzed coverage
measures how much input was checked, not model certainty.

A user-supplied 364-word passage produced two isolated highlighted words: five of
2,017 analyzed characters, or 0.2479%. The interface displayed 0.2% marked coverage
and 100% analyzed coverage beside an AI-detected headline. The maximum uncalibrated
word score was 0.9998644792143758 against the retained cutoff 0.999836535297546.
The optional, existing 80%/90% coverage policy returned Human. That is a coverage
label, not independent evidence of human authorship. The input and full per-word
diagnostics remain private; the metadata-only record is
data/releases/private-app-research-caveats-v1/passage-diagnostic.json.

The headline communicates a broader conclusion than these sparse flags support.
The deployment adding research caveats preserved that behavior for comparison;
neither the checkpoint, evidence cutoff, raw API flag nor headline policy changed.

## Pangram reporting references

Pangram's [4 model card](https://www.pangram.com/research/model-card/pangram-4)
uses character-weighted segment composition for its document label: Human at
90% human-labeled characters, AI at 80% AI-labeled characters, Mixed otherwise.
The [4.1 card](https://www.pangram.com/research/model-card/pangram-4-1) retains
the document outputs. Its [reporting guidance](https://www.pangram.com/knowledge-hub/what-should-i-do-if-a-student-submits-ai-work)
separates text share from certainty and places segment confidence in Details.
References checked 7 December 2026. No user text was submitted to Pangram.

Telltale's binary word evidence is not Pangram's three-class segment prediction.
Borrow the separation of summary and diagnostics without claiming equivalence,
calibrated probabilities, or a commercial detector's validation guarantees.

## Proposed presentation

For this sparse case, show **Low AI-like evidence**, with a secondary line stating
**0.25% of analyzed text marked**. Explain that isolated flags do not establish
AI authorship. Do not replace that with a confident Human verdict.

Keep an expandable **Details** section for marked words and source context, raw
scores versus the cutoff, exact checkpoint/version, analyzed coverage, window
counts and the underlying any-evidence flag. Keep numeric diagnostics available
in the API/download. The 100% analyzed-coverage figure should not dominate the
document judgment or appear to be an authorship confidence estimate.

Use the already configured coverage-policy boundaries as the starting point for
discussing document-level wording rather than tuning a new cutoff to this example.
Short or incompletely analyzed inputs need an explicit unscored/incomplete status.
Any future presentation policy must have a separate version and recorded examples;
retain original detector outputs for experimental comparisons. This review does
not authorize retraining, confidence calibration, smoothing or suppressing raw flags.
