"""Qwen language-only LoRA classifier; no vision tower or token-generation head."""
import os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['USE_HUB_KERNELS'] = '0'
import json
import torch
from torch import nn
from safetensors import safe_open
from peft import LoraConfig, get_peft_model
from transformers import AutoTokenizer, Qwen3_5TextConfig, Qwen3_5TextModel
from prose_detector.common.storage import ROOT

class DecoderClassifier(nn.Module):
    def __init__(self, path):
        super().__init__()
        config = Qwen3_5TextConfig(**json.loads((path/'config.json').read_text())['text_config'])
        config.use_cache = False
        config._attn_implementation = 'sdpa'
        previous_dtype = torch.get_default_dtype()
        try:
            torch.set_default_dtype(torch.bfloat16)
            backbone = Qwen3_5TextModel(config)
        finally:
            torch.set_default_dtype(previous_dtype)
        index = json.loads((path/'model.safetensors.index.json').read_text())['weight_map']
        prefix = 'model.language_model.'
        weights = {}
        for filename in sorted(set(index.values())):
            with safe_open(path/filename, framework='pt', device='cpu') as checkpoint:
                for name in checkpoint.keys():
                    if name.startswith(prefix):
                        weights[name[len(prefix):]] = checkpoint.get_tensor(name)
        backbone.load_state_dict(weights, strict=True, assign=True)
        self.backbone = get_peft_model(backbone, LoraConfig(r=8, lora_alpha=16,
            lora_dropout=0.05, target_modules=['q_proj', 'v_proj', 'gate_proj', 'up_proj', 'down_proj']))
        self.head = nn.Linear(config.hidden_size, 2)

    def forward(self, input_ids, attention_mask):
        hidden = self.backbone(input_ids=input_ids, attention_mask=attention_mask, use_cache=False).last_hidden_state
        positions = torch.arange(hidden.shape[1], device=hidden.device).expand_as(attention_mask)
        last = positions.masked_fill(~attention_mask.bool(), -1).max(dim=1).values
        if bool((last < 0).any()):
            raise ValueError('Empty input')
        pooled = hidden[torch.arange(hidden.shape[0], device=hidden.device), last]
        return self.head(pooled.float())

def runtime_check():
    torch.manual_seed(42)
    path = ROOT/'models/qwen3.5-2b'
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    model = DecoderClassifier(path).to('cuda').train()
    batch = tokenizer(['The lamp stood by the window.', 'Rain fell across the garden.'],
        padding=True, return_tensors='pt').to('cuda')
    batch = {k: batch[k] for k in ('input_ids', 'attention_mask')}
    parameter = next(p for n,p in model.named_parameters() if 'lora_B' in n)
    before = parameter.detach().clone()
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-4)
    with torch.autocast('cuda', dtype=torch.bfloat16):
        logits = model(**batch)
        loss = nn.functional.cross_entropy(logits, torch.tensor([0,1],device='cuda'))
    assert torch.isfinite(loss)
    loss.backward()
    assert parameter.grad is not None and torch.isfinite(parameter.grad).all()
    optimizer.step()
    assert bool((before != parameter.detach()).any())
    result = {'purpose': 'Runtime check only, arbitrary toy labels, no detector performance claim',
        'model': 'Qwen/Qwen3.5-2B', 'revision': '15852e8c16360a2fea060d615a32b45270f8a8fc',
        'language_weights_loaded_strictly': True, 'lora_updated': True,
        'trainable_parameters': sum(p.numel() for p in model.parameters() if p.requires_grad),
        'total_parameters': sum(p.numel() for p in model.parameters()),
        'peak_allocated_bytes': torch.cuda.max_memory_allocated(), 'saved_trained_model': False}
    out = ROOT/'experiments/neural-runtime'
    out.mkdir(parents=True, exist_ok=True)
    (out/'decoder-check.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    runtime_check()
