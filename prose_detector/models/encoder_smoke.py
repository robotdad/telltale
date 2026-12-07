"""Download one pinned safe checkpoint and verify a classification-head update."""
import json
import os
import time
from prose_detector.common.storage import ROOT, check

os.environ['HF_HOME'] = str(ROOT / 'cache/huggingface')
os.environ['HF_HUB_DISABLE_XET'] = '1'


def main():
    import torch
    from huggingface_hub import HfApi, snapshot_download
    from transformers import AutoConfig, AutoTokenizer, AutoModelForSequenceClassification
    torch.manual_seed(42)
    torch.set_num_threads(8)
    model_id = 'answerdotai/ModernBERT-base'
    output = ROOT / 'models/modernbert-smoke.json'
    if output.exists():
        raise RuntimeError('Smoke receipt already exists; preserve previous result')
    info = HfApi().model_info(model_id, files_metadata=True)
    files = [f for f in info.siblings if f.rfilename in {
        'config.json', 'model.safetensors', 'tokenizer.json', 'tokenizer_config.json',
        'special_tokens_map.json', 'README.md', 'LICENSE'}]
    if not any(f.rfilename == 'model.safetensors' for f in files):
        raise RuntimeError('Expected single safetensors checkpoint absent')
    if any(f.size is None for f in files):
        raise RuntimeError('Cannot budget unknown model file size')
    projected = sum(f.size for f in files)
    if projected > 1024 ** 3:
        raise RuntimeError('Checkpoint exceeds 1 GiB model-download cap')
    check(projected * 2 + 100 * 1024 ** 2)
    path = snapshot_download(model_id, revision=info.sha,
                             allow_patterns=[f.rfilename for f in files])
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    config = AutoConfig.from_pretrained(path, local_files_only=True)
    config.num_labels = 2
    config.reference_compile = False
    config.id2label = {0: 'human', 1: 'generated'}
    config.label2id = {'human': 0, 'generated': 1}
    model = AutoModelForSequenceClassification.from_pretrained(
        path, config=config, local_files_only=True, attn_implementation='eager')
    for parameter in model.base_model.parameters():
        parameter.requires_grad = False
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model.to(device).train()
    batch = tokenizer(['This is a human-labelled plumbing fixture, not research data.',
                       'This is a generated-labelled plumbing fixture, not research data.'],
                      padding=True, truncation=True, max_length=128, return_tensors='pt').to(device)
    params = [p for p in model.parameters() if p.requires_grad]
    before = [p.detach().clone() for p in params]
    optimizer = torch.optim.AdamW(params, lr=1e-4)
    start = time.monotonic()
    loss = model(**batch, labels=torch.tensor([0, 1], device=device)).loss
    if not torch.isfinite(loss):
        raise RuntimeError('Non-finite loss')
    loss.backward()
    optimizer.step()
    changed = any(not torch.equal(a, b) for a, b in zip(before, params))
    if not changed:
        raise RuntimeError('Classification head did not update')
    result = {'model': model_id, 'revision': info.sha, 'checkpoint_bytes': projected,
        'device': device, 'torch': torch.__version__, 'trainable_parameters': sum(p.numel() for p in params),
        'loss': loss.item(), 'head_updated': changed, 'step_seconds': time.monotonic() - start,
        'peak_gpu_bytes': torch.cuda.max_memory_allocated() if device == 'cuda' else None,
        'purpose': 'Infrastructure smoke test only; artificial fixtures, no detector training or accuracy claim',
        'storage': check()}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
