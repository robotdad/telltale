"""CPU-only typography sensitivity check on one retained human false positive."""
import json
from pathlib import Path
import torch
from transformers import AutoConfig,AutoTokenizer,AutoModelForSequenceClassification

ROOT=Path('/local/telltale/experiments/encoder-ettin-layout-v2')


if __name__=='__main__':
    torch.set_num_threads(4)
    config=json.loads((ROOT/'run-config.json').read_text())
    cfg=AutoConfig.from_pretrained(config['model'],revision=config['revision'],cache_dir=ROOT/'cache')
    cfg.num_labels=2
    cfg._attn_implementation='sdpa'
    model=AutoModelForSequenceClassification.from_config(cfg)
    model.load_state_dict(torch.load(ROOT/'best-500.pt',map_location='cpu',weights_only=True),strict=True)
    model.eval()
    tokenizer=AutoTokenizer.from_pretrained(config['model'],revision=config['revision'],cache_dir=ROOT/'cache')
    rows=[]
    for name,text in json.loads((ROOT/'false-positive-variants.json').read_text()).items():
        with torch.inference_mode():
            logits=model(**tokenizer(text,return_tensors='pt',truncation=False)).logits[0]
        rows.append(dict(variant=name,margin=float(logits[1]-logits[0]),score=float(logits.softmax(-1)[1]),
                         runtime='CPU float32; original locked result used GPU bf16 autocast'))
    path=ROOT/'false-positive-probe.json'
    path.write_text(json.dumps(rows,indent=2)+'\n')
    print(path)
