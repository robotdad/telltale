"""Score retained Gemma heads on exactly the Ettin locked-test population at 0.5."""
import hashlib
import json
from pathlib import Path
import time
from accelerate import init_empty_weights
from safetensors import safe_open
import torch
from torch import nn
from transformers import AutoTokenizer, Gemma4TextConfig, Gemma4TextModel
from gemma_reference import pooled, ROOT


def main():
    folder=ROOT/'locked-tests'
    folder.mkdir(exist_ok=True)
    source=Path('/local/telltale/experiments/encoder-ettin-layout-v2')
    inputs=source/'locked-test-inputs.jsonl'
    spec=json.loads((source/'locked-test-config.json').read_text())
    if hashlib.sha256(inputs.read_bytes()).hexdigest()!=spec['inputs_sha256']:
        raise ValueError('Test inputs differ from Ettin')
    heads={}
    hashes={}
    for n in (200,500,1000):
        path=ROOT/f'frozen-head-{n}.pt'
        hashes[str(n)]=hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
        heads[n]=nn.Linear(2816,2)
        heads[n].load_state_dict(torch.load(path,map_location='cpu',weights_only=True),strict=True)
        heads[n].eval()
    (folder/'config.json').write_text(json.dumps(dict(cutoff=.5,inputs_sha256=spec['inputs_sha256'],
            head_sha256=hashes,rule='same normalized inputs, all nine length cells; no cutoff fitting'),indent=2))
    torch.set_num_threads(8)
    started=time.monotonic()
    checkpoint=json.loads((ROOT/'checkpoint.json').read_text())
    path=Path(checkpoint['path'])
    cfg=Gemma4TextConfig(**json.loads((path/'config.json').read_text())['text_config'])
    cfg.use_cache=False
    cfg._attn_implementation='sdpa'
    with init_empty_weights(include_buffers=False):
        model=Gemma4TextModel(cfg)
    weights={}
    index=json.loads((path/'model.safetensors.index.json').read_text())['weight_map']
    for file in sorted(set(index.values())):
        with safe_open(path/file,framework='pt',device='cpu') as tensors:
            for key in tensors.keys():
                if key.startswith('model.language_model.'):
                    weights[key.removeprefix('model.language_model.')]=tensors.get_tensor(key)
    model.load_state_dict(weights,strict=True,assign=True)
    del weights
    model.cuda().requires_grad_(False).eval()
    tokenizer=AutoTokenizer.from_pretrained(path)
    rows=[json.loads(s) for s in inputs.read_text().splitlines()]
    for test in (200,500,1000):
        outputs={n:[] for n in heads}
        for i,row in enumerate(rows):
            tokens=tokenizer(row['views'][str(test)],truncation=False)['input_ids']
            if len(tokens)>cfg.max_position_embeddings:
                raise ValueError('Unapproved truncation')
            with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                vector=pooled(model,torch.tensor([tokens],device='cuda')).cpu()
            with torch.inference_mode():
                for n,head in heads.items():
                    logits=head(vector)[0]
                    outputs[n].append({k:v for k,v in row.items() if k!='views'}|
                        dict(train_length=n,test_length=test,margin=float(logits[1]-logits[0]),
                             score=float(logits.softmax(-1)[1])))
            if i%25==0:
                (folder/'progress.json').write_text(json.dumps(dict(state='scoring',test_length=test,
                    units=i+1,total=len(rows),elapsed_seconds=time.monotonic()-started),indent=2))
        for n,output in outputs.items():
            (folder/f'predictions-{n}-{test}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in output))
    (folder/'progress.json').write_text(json.dumps(dict(state='complete',elapsed_seconds=time.monotonic()-started)))


if __name__=='__main__':
    main()
