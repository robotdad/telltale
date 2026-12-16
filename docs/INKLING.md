# Run Telltale Inkling v1.0

**Experimental English detector for research and education only.** False alerts and missed passages are possible. The output cannot prove authorship or support formal decisions about people or work.

[Method, full comparison and limitations](INKLING-STUDY.md) · [Weights](https://huggingface.co/robotdad/telltale-inkling-2-mini-v1.0) · [Source](../prose_detector/inkling) · [Measured timings](inkling-v1.0/timings.json)

This command-line release is separate from [Telltale v1.1](QUICKSTART.md), the smaller Ettin detector used by the app. The Inkling adapter needs the upstream [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) checkpoint. No training is required. Keep this environment separate from the app because the two runtimes use different Transformers versions.

## What it costs to run

| Local configuration | 200 words | 600 words | 1,000 words | Peak allocator |
|---|---:|---:|---:|---:|
| Inkling v1.0 · M4 Max · MLX | 0.329 s | 0.761 s | 1.272 s | 16.77 GiB |
| Inkling v1.0 · DGX Spark GB10 · CUDA and CPU | 1.831 s | 2.917 s | 4.065 s | 25.42 GiB |
| Telltale v1.1 · DGX Spark GB10 · CUDA | 0.019 s | 0.046 s | 0.048 s | 1.55 GiB |

These are medians of five warm single-document scans after one untimed-for-median scan at each length. Both machines have 128 GB unified memory. The [benchmark](../prose_detector/inkling/__main__.py) repeats the same six invented sentences and truncates at each word count (250, 745 and 1,240 Inkling tokens). These timings include tokenization, forward passes, scoring and highlight selection. The v1.1 scanner also prepares its standard detailed API result. There is no network, download or file I/O in the timed scan. The passages are timing fixtures only.

With the model already on disk, construction plus the first 200-word scan took 3.02 s on MLX and 279.31 s on the Spark. Telltale v1.1 loads lazily and took 12.63 s through its first result. These observations exclude interpreter startup and external checkpoint verification. The Spark loader deliberately pauses between layer transfers, waits for memory pressure to subside, expands quantized experts to BF16, places six prefix expert blocks on the CPU and uses eager attention. PyTorch used its slower reference causal convolution. MLX uses the quantized implementation. The Spark numbers describe that conservative path, not a hardware speed limit. The allocator figures are MLX and PyTorch CUDA high-water marks. They exclude other host memory, particularly CPU conversion and offloaded weights. The Spark loader checks for at least 84 GiB available before conversion. We have not qualified smaller machines.

On 24 existing evaluation documents (eight of each kind, 8,058 words) the two single-document implementations agreed on all alerts, 15 positive. Exact word spans matched on 23. Word logits correlated at 0.99980. Numerical differences from quantization, padding, batching and backends can move a boundary. The study's accuracy tables use grouped MLX scores and the original CPU boundary implementation. The portable NumPy boundary decoder reproduced every stored word mask on those scores for all six rules across 4,782 inputs. This is a decoder replay, not a claim of identical inference everywhere.

## Set up a separate checkout

Use Git, uv, Python 3.12 and a POSIX shell. Run the commands from the project root. The [Inkling Lab](https://github.com/robotdad/inkling-lab) has additional hardware checks and runtime details.

```bash
git clone --branch inkling-v1.0 --depth 1 https://github.com/robotdad/telltale.git
cd telltale
uv venv --managed-python --python 3.12 .venv
source .venv/bin/activate
```

### Apple silicon

The measured MLX-LM build came from [this specific revision](https://github.com/ml-explore/mlx-lm/commit/de9a97b3080b56a8f8de5846c0562c7a84ffba85). The implementation uses its loop interface. Check the exact revision before building.

```bash
uv pip install 'mlx==0.32.5' 'mlx-metal==0.32.5' 'transformers==5.27.1' \
  'huggingface-hub==2.7.0' 'safetensors==0.8.0' 'tokenizers==0.23.3' \
  'tiktoken==0.14.0' 'numpy==2.5.5' 'sentencepiece==0.2.3' \
  'protobuf==7.37.0' pyyaml jinja2 pillow 'setuptools>=80' 'setuptools-scm>=9' wheel
rev=de9a97b3080b56a8f8de5846c0562c7a84ffba85
git init local-data/mlx-lm
git -C local-data/mlx-lm fetch --depth=1 https://github.com/ml-explore/mlx-lm.git "$rev"
git -C local-data/mlx-lm checkout --detach "$rev"
test "$(git -C local-data/mlx-lm rev-parse HEAD)" = "$rev" || exit 1
SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MLX_LM=0.32.2+inkling.de9a97b \
  uv pip install --no-build-isolation --no-deps ./local-data/mlx-lm
backend=mlx
```

### NVIDIA DGX Spark

This path was tested on Linux arm64 with CUDA 13.0. Use matching Python headers and a compatible NVIDIA driver.

```bash
uv pip install --default-index https://download.pytorch.org/whl/cu130 'torch==2.14.1+cu130'
uv pip install 'transformers==5.27.1' 'accelerate==1.16.0' 'huggingface-hub==2.7.0' \
  'safetensors==0.8.0' 'psutil==7.2.2' 'numpy==2.5.5' 'tokenizers==0.23.3'
backend=cuda
```

## Download and scan

The upstream model is about 20 GB. The detector file is 361,944 bytes. The code checks its SHA-256, the rule configuration and tokenizer. Standard chat and PEFT loaders do not implement the detector.

```bash
hf download thinkingmachines/Inkling-2-Mini \
  --revision 5703cc202c340ac1bfcaa761345d5fd4cfc1d21c \
  --include '*.json' '*.safetensors' --local-dir local-data/inkling-base
hf download robotdad/telltale-inkling-2-mini-v1.0 \
  --revision 0b82eceb5b01a3feb940d3541659d53206443715 \
  --local-dir local-data/inkling-detector
export OPENBLAS_NUM_THREADS=1
python -m prose_detector.inkling --backend "$backend" --base local-data/inkling-base \
  --adapter local-data/inkling-detector --benchmark
```

For an actual document replace the benchmark flag with `--file example.txt`, or pipe UTF-8 text to standard input. Supply at least 64 canonical words. That is an implementation floor, with little evidence for very short documents. A process loads one detector. To avoid repeated load cost in a script, instantiate `prose_detector.inkling.detector.Detector(base, adapter, backend)` once and call `analyze(text)` sequentially. Do not call the same instance concurrently.

The JSON result gives word count, processed token count including repeated context, number of highlighted words and zero-based half-open word spans. For example, [12, 20] covers word indices 12 through 19. Use `detector.words(text)` to recover the word sequence after Unicode NFKC normalization, splitting on whitespace and dropping standalone Markdown heading markers. No source text is returned. Use `--mode original`, `--mode adaptive14`, `--mode sustained2` or the default `--mode adaptive2` for the four main settings. The numbers in the mode names count allowed alerts on 548 development documents. They are neither percentages nor confidence levels.

## Evaluate your own labeled panel

Each JSONL record has a UTF-8 text field, a kind (`human`, `ai` or `mixed`) and `ai_spans` using those same word coordinates. Use an empty list for human writing and the full interval for generated writing. This invented fixture demonstrates the format only.

```bash
python -c 'import json; print(json.dumps({"kind":"mixed","text":"north south "*50,"ai_spans":[[20,60]]}))' > local-data/example.jsonl
python -m prose_detector.inkling.evaluate --backend "$backend" --base local-data/inkling-base \
  --adapter local-data/inkling-detector local-data/example.jsonl
python -m unittest discover -s tests -p 'test_inkling.py'
```

The evaluator groups chunks by length as in the study and reports aggregate counts for all six settings. Use `--single` for batch size one. Keep author and source groups disjoint between calibration and evaluation. Separate constructed insertions from writing generated in context and report false human alerts as well as word coverage. To repeat the v1.1 reference timing, use its [own environment](QUICKSTART.md) with this checkout and run `python -m prose_detector.inkling.compare_ettin --model-dir local-data/models/telltale-v1.1`.

The Telltale contributions use the [MIT license](../LICENSE). The base checkpoint retains its [upstream Apache 2.0 terms](https://huggingface.co/thinkingmachines/Inkling-2-Mini).
