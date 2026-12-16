# Where does generated writing begin and end?

**Telltale Inkling v1.0 · Experimental English detector for research and education only.** We evaluated a limited collection of writing. The system can falsely flag human work or miss extensive AI involvement. Do not use its output for grading, disciplinary action, authentication, employment or publication decisions.

[Run the detector](INKLING.md) · [Weights](https://huggingface.co/robotdad/telltale-inkling-2-mini-v1.0) · [Code](../prose_detector/inkling) · [Aggregate results](inkling-v1.0/results.json) · [Timing samples](inkling-v1.0/timings.json)

## Published defaults side by side

**Telltale v1.1** is the Ettin detector in the app. **Telltale Inkling v1.0** is the separate research release. Its default is `adaptive2`. The two detectors answered different questions well. Inkling found 114 more constructed insertions. Ettin found nine more documents where a generator wrote in context. Across those 227 documents, Inkling highlighted more of the generated words, but also more human words.

| Same English inputs for both detectors | Telltale v1.1 (Ettin) | Telltale Inkling v1.0 (adaptive2) |
|---|---:|---:|
| **Constructed insertions** | | |
| At least one inserted AI word found | 86 / 384 | 200 / 384 |
| At least half the inserted AI words found | 59 / 384 | 190 / 384 |
| Human-only substitutions falsely flagged | 0 / 384 | 3 / 384 |
| **757 documents** | | |
| Human documents falsely flagged | 1 / 350 | 0 / 350 |
| Fully generated documents found | 180 / 180 | 180 / 180 |
| Context-written mixtures with at least one AI word found | 188 / 227 | 179 / 227 |
| Context-written mixtures with at least half the AI words found | 149 / 227 | 169 / 227 |
| AI words highlighted in those mixtures | 32,751 / 48,584 (67.41%) | 38,218 / 48,584 (78.66%) |
| Human words highlighted in those mixtures | 149 / 81,675 (0.18%) | 254 / 81,675 (0.31%) |
| **Other human documents falsely flagged** | | |
| Six English genres | 5 / 1,712 | 2 / 1,712 |
| Human Detectors magazine articles | 32 / 150 | 11 / 150 |
| Enron emails | 8 / 603 | 1 / 603 |
| Blog posts | 0 / 600 | 2 / 600 |

A false flag means at least one human word was highlighted. A detector can find a mixture yet miss most of the AI words inside it. Changing the test from one word to half the AI words reverses which detector leads on the context-written mixtures. The constructed tests also depend heavily on [where the insertion occurs](#why-placement-matters). These results informed our choice of Inkling default.

### Which releases produced the numbers?

- **[Telltale v1.1](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1/tree/5961a44acf77031b58b6c84d23c03c241addae63)** used 200-word prose windows and cutoff `0.9998977001452742`. We ran the published bundle on the 757 documents and the constructed tests. The last four rows reuse pre-release serving results from the same [source checkpoint and cutoff](../prose_detector/backend/releases.json). We did not rerun those rows after packaging. The earlier Ettin v1.0 rollback model is outside this comparison.
- **[Telltale Inkling v1.0](https://huggingface.co/robotdad/telltale-inkling-2-mini-v1.0/tree/0b82eceb5b01a3feb940d3541659d53206443715)** used the full-run adapter, both heads and [default settings](https://huggingface.co/robotdad/telltale-inkling-2-mini-v1.0/blob/0b82eceb5b01a3feb940d3541659d53206443715/detector.json). We scored documents in batches on MLX. Replaying the released decoder on the saved word scores reproduced every highlight across 4,782 inputs for all six settings. This checks the decoding step. [Single-document scans on different hardware](INKLING.md#what-it-costs-to-run) can give slightly different boundaries.

## How changing Inkling’s settings affects results

The first and last columns of numbers repeat the two defaults above. The middle three columns change only how Inkling selects highlights. **`original` is an alternative Inkling rule**, and all four Inkling columns use the same released weights. The original and adaptive14 settings each flagged 14 of 548 human calibration documents. The sustained2 and adaptive2 settings each flagged two. The CLI defaults to adaptive2 because of its more conservative performance on human texts and its better short-insertion detection than sustained2. Telltale v1.1 remains the app default. We selected the research default after inspecting results.

| Measure | Ettin v1.1 | Inkling original | Inkling adaptive14 | Inkling sustained2 | Inkling v1.0 default (adaptive2) |
|---|---:|---:|---:|---:|---:|
| **Human documents falsely flagged** | | | | | |
| Six English genres / 1,712 | 5 | 21 | 23 | 5 | 2 |
| Human Detectors magazine articles / 150 | 32 | 41 | 45 | 17 | 11 |
| Enron emails / 603 | 8 | 13 | 15 | 6 | 1 |
| Blog posts / 600 | 0 | 7 | 11 | 2 | 2 |
| Human text substituted into human text / 384 | 0 | 7 | 6 | 3 | 3 |
| **AI insertions found in 200-word texts** | | | | | |
| 16 words / 96 | 0 | 8 | 23 | 2 | 11 |
| 32 words / 96 | 4 | 34 | 42 | 23 | 29 |
| 64 words / 96 | 25 | 82 | 82 | 68 | 73 |
| 96 words / 96 | 57 | 94 | 92 | 89 | 87 |
| All four lengths / 384 | 86 | 218 | 239 | 182 | 200 |
| **757 documents** | | | | | |
| Human documents falsely flagged / 350 | 1 | 8 | 10 | 1 | 0 |
| Fully generated documents found / 180 | 180 | 180 | 180 | 180 | 180 |
| Context-written mixtures found / 227 | 188 | 204 | 206 | 190 | 179 |
| AI words found in mixtures / 48,584 | 67.41% | 79.01% | 83.31% | 76.04% | 78.66% |
| Human words flagged in mixtures / 81,675 | 0.18% | 0.36% | 0.41% | 0.36% | 0.31% |

Every row compares the same inputs. A human false alert means at least one highlighted word. A mixed hit requires at least one highlighted AI word. That can be a weak test. Requiring half the inserted words gave 59, 211, 228, 181 and 190 hits respectively out of 384. All five settings found all 96 standalone generated controls. The six-genre figures include 428 fiction, 600 expository, 298 journalism, 144 essays and personal writing, 206 correspondence and 36 poetry documents. We kept only inputs supported by the default 200-word v1.1 prose scanner, excluding 39 of 1,751 six-genre cases and 1,389 of 1,992 emails. Two repeated emails had no effect on counts. Some transfer works supplied the constructed tests. Keep these denominators separate.

### Why placement matters

Each of 96 matched source triples supplied a human host, another human donor and an AI donor in the same genre. The four genres were fiction, expository prose, journalism and essays or personal writing. A 200-word host had 16, 32, 64 or 96 consecutive words replaced by the corresponding words of either donor. Each length has 32 placements at the start, 32 in the middle and 32 at the end. Donor and host offsets match. A generator's opening therefore occurs at the start. We cannot separate position from the language characteristic of openings.

For the 192 shortest insertions, adaptive2 found **37/64 at the start, 3/64 in the middle and 0/64 at the end**. Adaptive14 found 53, 8 and 4. The next discriminating test would move the identical donor excerpt among all three positions, vary its source offset independently and include context-written passages. The present result gives no reason to assume that a short generated ending will be detected.

### Sampling and uncertainty

The calibration texts came from 209 development source groups. The 757 documents came from 606 groups disjoint from this training and calibration. Their 227 mixtures came from 76 groups with generated text before, inside or after human writing (76, 75 and 76 cases). Other passages from these groups appeared in earlier work. The 757 comparison informed the new rules. We fixed the adaptive design before collecting the full adapter's additional benchmark results. Earlier model variants had seen these benchmark materials in evaluation. This is a repeated research comparison. No external replication is claimed.

We resampled source groups together in 6,000 paired draws with seed 605, using percentile intervals. Within the 96 matched triples all lengths from a triple stay together. Adaptive2 versus sustained2 gained 15 of 192 short insertions with no losses, +7.81 percentage points (95% interval +4.17 to +11.98). Adaptive2 versus v1.1 on six-genre false alerts differed by −0.18 points (−0.47 to +0.12). On the articles the difference was −14.00 points (−21.33 to −6.67). Intervals condition on cutoffs and omit calibration uncertainty and selection across multiple comparisons. Small event counts, limited contemporary fiction, incomplete author linkage and shared collections constrain generalization. Do not infer a zero population error rate from a zero count.

## Training history leading to Inkling v1.0

1. **Probe.** We used [Inkling 2 Mini](https://thinkingmachines.ai/news/inkling-2-mini/) at revision `5703cc202c340ac1bfcaa761345d5fd4cfc1d21c`. It repeats its middle layers three times per token. The token state is causal. We compared the three visits to block 17 and the final text representation. Each independent 2,305-parameter linear classifier used RMS-normalized token features averaged within a word. We cached labeled features in FP16 and trained FP32 zero-initialized heads on 2,048 windows (640 human, 640 generated, 768 mixed) from 1,204 groups. Adam, learning rate 0.0003, seed 42, three shuffled passes over 256 batches. On 96 exploratory mixtures, the third visit with individual word decisions recovered 19.12% of AI words and the final representation recovered 25.10%. Third-visit decisions flagged fewer human words in those mixtures (23 versus 54). We retained the third-visit head. That choice used evaluation evidence.
2. **Pilot adaptation.** One pass over the same windows in batches of four trained rank-8 changes to two projections with Adam at 0.0005. A single-word peak recovered only 1.83% of the AI wording, while a 32-word mean recovered 78.18% and included 424 human words. The original cutoff was set just above the second-highest document statistic on 300 human development texts. These are pilot results. The pilot adapter is absent from the release.
3. **Boundaries.** We trained a two-direction GRU with 16 hidden units per direction, input equal to each word logit divided by three and a scalar linear output. It can use later scores when deciding where a highlight ends. Pilot score sequences from 640 labeled cases trained the head. Another 160 cases from 20 validation groups supported penalty selection. We used 16 epochs, shuffled batches of 40, AdamW at 0.009, weight decay 0.001, gradient norm limit 1, weighted binary cross-entropy with five times the weight inside candidate regions. Primary seed 43, checks at 117 and 603. We minimized human words retained on validation while limiting AI coverage losses and preserving overlap. A 0.125 grid from −12 to 12 yielded a penalty of 1.875. On an earlier 282-mixture panel, trimming cut human words flagged from 2,419 to 133 with AI coverage dropping from 81.17% to 78.07%. All 246 detections were retained. The GRU stayed frozen for the full run.
4. **Context.** Overlapping 200-word windows repeatedly reset the causal prefix. On 81 development mixtures the pilot found 65 with ordinary overlaps, 68 after masking covered starts and 71 with the longer-context method. Mean absolute end error fell from 21.88 to 18.29 words on 42 common internal endings, short of a 25% improvement target.
5. **Full run.** We initialized fresh low-rank updates on a DGX Spark. Only the attention output projections of zero-based blocks 15 and 17 changed. Each adds twice the product of its input with a 3,072 × 8 matrix and an 8 × 2,304 matrix. The same change applies on each of three visits. The first matrix starts normal with standard deviation one over the square root of its input width. The second starts at zero. The base, third-visit readout and boundary head stayed fixed. Total trainable parameters were 86,016. The public detector contains those plus 2,305 readout and 1,857 GRU and output parameters.

### Data and optimization

See [source map](SOURCE-MAP.md), [data provenance](DATA-PROVENANCE.md), [generation record](GENERATION-RECORD.md) and [generator roles](../configs/generator_roles.json). Only training-split direct supervision was eligible. We verified original tokenizer IDs and text hashes, excluded edited and revision-chain cohorts, and ignored conflicting or unlabeled words. Of 71,771 windows, 2,054 belonged to three excluded historical generators. We split two overlength windows into four and added 3,159 extended views reconstructed from overlapping windows with matched source coordinates, words and known labels, at most one extended view per document. These views share source material.

The run used 72,878 examples in 1,574 groups, 23,103,313 Inkling tokens, 4,088,687 human words, 12,322,834 AI words and 63,040 ignored words. Weights within each category decrease with the inverse square root of examples per parent. Target contributions were 30% human, 30% independent AI, 35% mixed and 5% AI-only windows from conditional generation. We spread example weights over their labeled words and normalized each optimizer step. Effective human loss weight was 46.29%. The 6,661 mixed examples contained both labels.

At the third core exit, divide each token vector by its RMS (floor the mean square at 1e−12), project to one logit and average contributing token logits by word. Minimize weighted binary cross-entropy on the word logits. One pass used Adam, seed 427, norm clipping at 1, 5,954 optimizer steps, length-grouped accumulation to at least ten examples except the final remainder, 3% linear warmup to 0.00015, then cosine decay to 0.000015. The main run used BF16 backbone conversion, FP32 updates, CPU placement of six prefix expert blocks and recomputation during backward passes. We resumed from saved optimizer and cursor state after interruptions and verified the last checkpoint on reload. No language generation loss was used.

## How to turn word scores into alerts

The [implementation](../prose_detector/inkling/detector.py) is the scoring specification. For the full-run evaluations we extracted word scores on MLX, then applied the fixed boundary head on CPU. We used canonical word sequences, no extra special tokens and chunks up to 2,048 tokens with roughly half overlap in words. Discard the first 32 words of later chunks where already covered, averaging remaining overlap. Group by token length with upper bounds 400, 768, 1,152 and 2,048 and batch sizes 8, 4, 3 and 1. Right-pad with token zero to a multiple of 32. The CLI uses single-document scoring. Batching can affect numerical results.

- **original** accepts the union of 32-word windows averaging at least 2.551714555593208. This is a logit threshold.
- **Failed strict correction.** Matching v1.1's zero alerts on the 548 calibration texts raised the cutoff to 5.063796691596509. One human passage determined it. This found only 140/227 mixtures and 43.92% of AI words. Of 17,048 AI words lost against original Inkling, 10,463 were lost inside documents that still triggered. We separated the decision to report a region from the decision about how much to highlight.
- **peak2** retains original candidate regions containing a sufficiently high 32-word peak. **sustained1** and **sustained2** sum the positive excess of each 32-word mean above the original cutoff in a candidate region. The suffix gives allowed calibration alerts. Overlapping windows are dependent.
- **adaptive2** and **adaptive14** search 8, 16, 32 and 64 words. Keep the original 32-word starting threshold. At each other width start halfway between the 14th and 15th highest human document maxima in development. Merge passing windows that touch or overlap within each width. Divide each region's summed positive excess by width. Calibrate on the maximum across regions and widths per document, using the next representable double above the first disallowed score. Keep passing regions and merge across widths. No test insertion length is supplied.
- For every accepted region keep the nonempty contiguous subinterval maximizing the sum of GRU outputs minus 1.875 per word, preferring a longer interval on ties. This stage cannot veto a region. It can still include human words. The exact [settings](https://huggingface.co/robotdad/telltale-inkling-2-mini-v1.0/blob/main/detector.json) travel with the tensors.

## Reproduction scope

[Numeric results](inkling-v1.0/results.json) contain counts for all six configurations. Flags count any highlight, hit requires overlap, half requires at least half the AI words, tp and fp count AI and human words highlighted, ai and human are their denominators. Paired values compare document-level rates in percentage points. The [timing file](inkling-v1.0/timings.json) includes all repeated measurements. Private passages and source-bearing prompts are excluded. We provide inference, labeled-panel evaluation, aggregate evidence and the training recipe. Exact retraining or independent reproduction of every panel requires the controlled inputs. No claim about reliable detection of edited prose follows from these insertion results.

Related work includes [GigaCheck](https://aclanthology.org/2026.findings-acl.213/) on document and span decisions, [LA-CPD](https://arxiv.org/abs/2609.33787) on segmentation from local evidence, [adaptive token smoothing](https://arxiv.org/abs/2607.21458) and [low false-positive evaluation](https://aclanthology.org/2025.findings-naacl.271/). These informed the questions. Our threshold rules are separate heuristics.
