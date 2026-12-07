"""Qualify Gemma's text backbone and train frozen-feature detector heads."""
import json
from pathlib import Path
import time

import numpy as np
from accelerate import init_empty_weights
from safetensors import safe_open
import torch
from torch import nn
from transformers import AutoTokenizer, Gemma4TextConfig, Gemma4TextModel

ROOT=Path('/local/telltale/experiments/gemma-layout-v2')


def save(name,value):
    path=ROOT/'results'/name
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value,indent=2)+'\n')
    temporary.replace(path)


class LoRA(nn.Module):
    def __init__(self,base):
        super().__init__()
        self.base=base
        self.a=nn.Linear(base.in_features,16,bias=False,device=base.weight.device,dtype=base.weight.dtype)
        self.b=nn.Linear(16,base.out_features,bias=False,device=base.weight.device,dtype=base.weight.dtype)
        nn.init.kaiming_uniform_(self.a.weight,a=5**.5)
        nn.init.zeros_(self.b.weight)

    def forward(self,x):
        return self.base(x)+2*self.b(self.a(x))


def pooled(model,tokens):
    out=model(input_ids=tokens,attention_mask=torch.ones_like(tokens),use_cache=False).last_hidden_state
    return out[:,-1].float()


def main():
    torch.set_num_threads(8)
    torch.manual_seed(42)
    (ROOT/'results').mkdir(exist_ok=True)
    spec=json.loads((ROOT/'checkpoint.json').read_text())
    path=Path(spec['path'])
    cfg=Gemma4TextConfig(**json.loads((path/'config.json').read_text())['text_config'])
    cfg.use_cache=False
    cfg._attn_implementation='sdpa'
    with init_empty_weights(include_buffers=False):
        model=Gemma4TextModel(cfg)
    state={}
    index=json.loads((path/'model.safetensors.index.json').read_text())['weight_map']
    for file in sorted(set(index.values())):
        with safe_open(path/file,framework='pt',device='cpu') as source:
            for key in source.keys():
                if key.startswith('model.language_model.'):
                    state[key.removeprefix('model.language_model.')]=source.get_tensor(key)
    model.load_state_dict(state,strict=True,assign=True)
    del state
    model=model.cuda().eval().requires_grad_(False)
    tokenizer=AutoTokenizer.from_pretrained(path)
    rows=[json.loads(s) for s in (ROOT/'inputs.jsonl').read_text().splitlines()]
    encoded={n:[tokenizer(r['views'][str(n)],truncation=False)['input_ids'] for r in rows] for n in (200,500,1000)}
    longest=max((len(tokens),n,i) for n,items in encoded.items() for i,tokens in enumerate(items) if rows[i]['split']=='train')
    if longest[0]>cfg.max_position_embeddings:
        raise ValueError('Unapproved truncation required')
    save('status.json',dict(state='fit_check',longest_train_tokens=longest[0],**spec))
    # A temporary adapter checks backward feasibility. Restore the exact frozen backbone afterward.
    replacements=[]
    for module in list(model.modules()):
        for name,child in list(module.named_children()):
            if name in ('q_proj','k_proj','v_proj','o_proj') and isinstance(child,nn.Linear):
                replacements.append((module,name,child))
                setattr(module,name,LoRA(child))
    if not replacements:
        raise ValueError('Attention projection targets missing')
    head=nn.Linear(cfg.hidden_size,2,device='cuda')
    tokens=torch.tensor([encoded[longest[1]][longest[2]]],device='cuda')
    before=torch.cuda.memory_allocated()
    started=time.monotonic()
    with torch.autocast('cuda',dtype=torch.bfloat16):
        logits=head(pooled(model,tokens))
        loss=nn.functional.cross_entropy(logits,torch.tensor([rows[longest[2]]['label']],device='cuda'))
    loss.backward()
    gradients=[p.grad for p in model.parameters() if p.requires_grad]
    if not gradients or any(g is None or not torch.isfinite(g).all() for g in gradients):
        raise ValueError('Adapter gradients missing or nonfinite')
    optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=1e-4)
    b=next(m.b.weight for m in model.modules() if isinstance(m,LoRA))
    initial=b.detach().clone()
    optimizer.step()
    if torch.equal(initial,b):
        raise ValueError('Adapter optimizer made no update')
    save('fit-check.json',dict(passed=True,longest_tokens=longest[0],adapter_modules=len(replacements),
         peak_allocated_bytes=torch.cuda.max_memory_allocated(),resident_before_forward=before,
         longest_forward_backward_seconds=time.monotonic()-started,finite_adapter_gradients=True,
         optimizer_update_verified=True,torch=torch.__version__,gpu=torch.cuda.get_device_name()))
    del optimizer,head,gradients,loss,logits,tokens,initial
    for module,name,base in replacements:
        setattr(module,name,base)
    del replacements,b
    model.requires_grad_(False).eval()
    torch.cuda.empty_cache()
    from train_ettin import scores
    started=time.monotonic()
    for n,items in encoded.items():
        features=[]
        for i,tokens in enumerate(items):
            with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                vector=pooled(model,torch.tensor([tokens],device='cuda')).cpu().numpy()[0]
            features.append(vector)
            if i%25==0:
                save('status.json',dict(state='extracting_frozen_features',length=n,examples=i+1,total=len(rows),
                                       elapsed_seconds=time.monotonic()-started))
        features=np.array(features)
        np.save(ROOT/f'features-{n}.npy',features)
        train=[i for i,r in enumerate(rows) if r['split']=='train']
        dev=[i for i,r in enumerate(rows) if r['split']=='development']
        torch.manual_seed(42)
        classifier=nn.Linear(cfg.hidden_size,2)
        optimizer=torch.optim.AdamW(classifier.parameters(),lr=5e-4)
        vectors=torch.from_numpy(features)
        labels=torch.tensor([r['label'] for r in rows])
        weights=torch.tensor([r['weight'] for r in rows])
        best=None
        for epoch in range(1,4):
            order=torch.tensor(train)[torch.randperm(len(train))]
            for offset in range(0,len(order),8):
                indices=order[offset:offset+8]
                loss=(nn.functional.cross_entropy(classifier(vectors[indices]),labels[indices],reduction='none')*weights[indices]).mean()
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
            with torch.inference_mode():
                probabilities=classifier(vectors[dev]).softmax(-1)[:,1].tolist()
            predictions=[{k:v for k,v in rows[i].items() if k not in ('views','weight')}|dict(score=float(p),length=n)
                         for i,p in zip(dev,probabilities)]
            metrics=scores(predictions)
            key=metrics['macro_ba'],-metrics['false_positives']
            if best is None or key>best:
                best=key
                torch.save(classifier.state_dict(),ROOT/f'frozen-head-{n}.pt')
                (ROOT/'results'/f'predictions-{n}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in predictions))
                save(f'head-{n}.json',dict(length=n,epoch=epoch,training_units=len(train),development_units=len(dev),**metrics))
    save('status.json',dict(state='frozen_reference_complete',elapsed_seconds=time.monotonic()-started))


if __name__=='__main__':
    main()
