"""Offline GPU training plumbing check. This is not an authorship experiment."""
import os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
import json
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from prose_detector.common.storage import ROOT

def main():
    torch.manual_seed(42)
    path = ROOT/'cache/huggingface/hub/models--answerdotai--ModernBERT-base/snapshots/8949b909ec900327062f0ebf497f51aef5e6f0c8'
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(path, num_labels=2,
        local_files_only=True, attn_implementation='sdpa', use_kernels=False).to('cuda')
    model.train()
    model.gradient_checkpointing_enable()
    # Arbitrary toy labels solely to verify gradient/update mechanics.
    batch = tokenizer(['The blue lamp stood beside the door.', 'Rain fell on the empty garden.'],
        return_tensors='pt', padding=True).to('cuda')
    labels = torch.tensor([0, 1], device='cuda')
    backbone = next(p for p in model.base_model.parameters() if p.requires_grad)
    before = backbone.detach().clone()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-5)
    with torch.autocast('cuda', dtype=torch.bfloat16):
        loss = model(**batch, labels=labels).loss
    assert torch.isfinite(loss)
    loss.backward()
    assert backbone.grad is not None and torch.isfinite(backbone.grad).all()
    optimizer.step()
    changed = bool(torch.any(before != backbone.detach()))
    assert changed
    result = {'purpose': 'Training runtime validation only; no performance claim',
        'model': 'ModernBERT-base', 'full_backbone_updated': changed,
        'gpu': torch.cuda.get_device_name(), 'torch': torch.__version__,
        'peak_allocated_bytes': torch.cuda.max_memory_allocated(), 'saved_trained_model': False}
    out = ROOT/'experiments/neural-runtime'
    out.mkdir(parents=True, exist_ok=True)
    (out/'encoder-check.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
