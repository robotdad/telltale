# Use Telltale

**Research and education only.** Training and evaluation used limited data; human
writing can be falsely flagged and AI writing missed. Do not use judgments for
grading, discipline, literary authentication or other formal decisions about people
or their work. See the [research-use limits](../README.md) before interpreting results.

Download the trained [model weights and inference runtime on Hugging Face](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1),
install this app, and run it locally. No training corpus, provider API keys, text
generation or retraining is needed. Text analysis runs on your machine.

## Requirements

The qualified inference environment is Linux, Python 3.12 and an NVIDIA CUDA GPU
supporting BF16, tested on an NVIDIA DGX Spark/GB10 with 128GB unified memory.
The model is approximately 395M parameters and the FP32 weights download is 1.58GB.
6–8GB GPU memory and 16GB system RAM are reasonable unvalidated planning estimates;
CPU, Apple MPS and native Windows inference are not qualified by this release.
See the [model card](https://huggingface.co/robotdad/telltale-ettin-400m-v1.1#resource-estimates)
for measured memory and numerical limitations. Use an isolated environment; keep
your installed GPU driver and other applications' environments intact.

Python's matching development headers and a C compiler are also required for
PyTorch/Triton's first-use compilation. On a dedicated Ubuntu machine, install
`python3.12-dev` and `build-essential` through the system's package manager before
creating the environment. On a shared machine, coordinate system package changes
with its operator or use the isolated-header option in [deployment](DEPLOYMENT.md#python-development-headers-on-a-shared-host).
CUDA availability alone does not test this prerequisite.

## Install and download

These commands use a Linux shell, including an SSH session. No browser is needed
on the serving machine. Source and model downloads are public and require no
account, token or provider API key.

```bash
git clone https://github.com/robotdad/telltale.git
cd telltale
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e . huggingface-hub==1.33.0

hf download robotdad/telltale-ettin-400m-v1.1 \
  --revision 5961a44acf77031b58b6c84d23c03c241addae63 \
  --local-dir local-data/models/telltale-v1.1
python -m pip install -r local-data/models/telltale-v1.1/requirements.txt
python -c "import torch; assert torch.cuda.is_available(), 'CUDA unavailable'; assert torch.cuda.is_bf16_supported(), 'BF16 unavailable'; print(torch.cuda.get_device_name(0))"
python -m prose_detector backend api models --model-dir local-data/models/telltale-v1.1
```

The [Hugging Face CLI guide](https://huggingface.co/docs/huggingface_hub/guides/cli)
describes login and downloads. The fixed model revision is the verified release,
rather than a moving `main`.
The `models` command checks every manifest payload hash before importing the
downloaded custom runtime. Hugging Face download metadata is allowed separately.
It lists model configuration without loading the weights onto the GPU. The model's
custom architecture/runtime is executable Python; use the reviewed repository and
revision. Checksums detect changed files; they do not establish trust in another model.
Do not install the legacy `encoder` extra for this model. The downloaded requirements
record the tested library versions. CUDA/ARM64 wheels must fit your platform; if a
compatible wheel is unavailable, stop and resolve the runtime rather than silently
changing precision or libraries. Installation on a new machine remains a hardware
qualification step, not a guarantee from package size alone.

## Start the app and API

```bash
python -m prose_detector backend api serve \
  --model-dir local-data/models/telltale-v1.1 --port 8080
```

Open **http://127.0.0.1:8080**. Paste text or open/drop a UTF-8 `.txt` or `.md` file,
then analyze it. The first supported analysis loads the model and may take longer.
Use at least 200 words of prose for an ordinary supported check. The app shows the
headline decision first, then highlighted evidence and analyzed coverage. An
unsupported short input is not a human verdict. The model score is not a calibrated
percentage likelihood of AI, and highlighted coverage is not percent AI authorship.

The same process serves both the web app and the API; no JavaScript build, separate
frontend server or paid inference service is needed. Ctrl+C stops it. Inputs are
not automatically saved by this launcher. Downloading an analysis in the browser
explicitly saves its text and results to the user's device.

For an SSH-only server, keep it bound to loopback and open a tunnel **from your own
computer**, substituting your own SSH destination:

```bash
ssh -N -L 8080:127.0.0.1:8080 your-ssh-host
```

Then open http://127.0.0.1:8080 in the browser on your computer. No model-server
port needs to be exposed publicly. For shared hosting, see [deployment](DEPLOYMENT.md).

## Check it works

```bash
curl --fail http://127.0.0.1:8080/health
curl --fail http://127.0.0.1:8080/ready
curl --fail http://127.0.0.1:8080/v1/models
```

`/health` proves HTTP liveness. `/ready` reports idle/busy and whether an adapter and
weights have actually loaded; `model_load_verified:false` before the first analysis
is normal. Neither endpoint alone proves successful inference. Analyze a permitted
200-word passage in the app and confirm the exact model ID, a scored result and
correct text/highlight coordinates. Avoid using somebody else's private text as a
test fixture. One analysis runs at a time; another receives a busy response.

For scripted analysis, save a local `request.json` using this shape, replacing the
instructional text with a real permitted passage:

```json
{"text":"Your passage goes here.","model_ids":["encoder-ettin-expanded-control-epoch-3"],"window_words":200,"form":"prose","short_text_policy":"unsupported"}
```

```bash
curl --fail-with-body http://127.0.0.1:8080/v1/analyze \
  -H 'Content-Type: application/json' --data-binary @request.json
```

Model-only use without the web app is also available:

```bash
python local-data/models/telltale-v1.1/predict.py --input your-local-text.txt
```

## If something fails

| Symptom | Next action |
| --- | --- |
| Download denied / repository not found | Check private-repository access and read-token login; never paste tokens into an issue |
| CUDA/BF16 check fails | Resolve the driver/runtime/GPU support; this release has no qualified CPU fallback |
| First analysis reports missing Python.h | Install matching Python development headers and check compiler include paths; restarting or redownloading weights will not supply headers |
| Integrity check fails | Download the pinned revision to a fresh directory; do not edit the weights/runtime/manifest to bypass it |
| Health works, analysis fails | Check the server console and GPU/runtime; liveness is not inference verification |
| Unsupported prose | Supply a longer passage; do not reinterpret unsupported as human |
| Busy response | Let the current analysis finish before retrying |

For an agent doing installation or deployment, use [agent runbook](AGENT-DEPLOYMENT.md).
For reproducing the research instead of using the model, use [REPRODUCING.md](REPRODUCING.md).

## Compare or roll back

Telltale v1.1 is the default; [MODEL-VERSIONS.md](MODEL-VERSIONS.md) pins both versions.
Download v1.0 at its listed revision, then repeat --model-dir to compare actual published bundles:

```bash
python -m prose_detector backend api serve \
  --model-dir local-data/models/telltale-v1.1 \
  --model-dir local-data/models/telltale-v1.0 --port 8080
```

The first directory is the startup default. Select Telltale v1.0 in the app for
comparison, or put its directory first to make it default. Preserve both complete
bundles, their manifests and the prior source release for rollback.
