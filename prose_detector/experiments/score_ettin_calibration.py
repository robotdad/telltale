"""Score the reserved calibration partition with each retained encoder checkpoint."""
import argparse
import hashlib
import json
from pathlib import Path
import torch
from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True)
    root = p.parse_args().root
    config = json.loads((root/'run-config.json').read_text())
    rows = [json.loads(s) for s in (root/'calibration-inputs.jsonl').read_text().splitlines()]
    if len(rows)!=918 or any(r['split']!='calibration' for r in rows):
        raise ValueError('Calibration partition mismatch')
    tokenizer = AutoTokenizer.from_pretrained(config['model'],revision=config['revision'],cache_dir=root/'cache')
    torch.set_num_threads(8)
    result = root/'calibration'
    result.mkdir(exist_ok=True)
    for n in config['lengths']:
        model_config = AutoConfig.from_pretrained(config['model'],revision=config['revision'],cache_dir=root/'cache')
        model_config.num_labels=2
        model_config._attn_implementation='sdpa'
        model = AutoModelForSequenceClassification.from_config(model_config)
        model.load_state_dict(torch.load(root/f'best-{n}.pt',map_location='cpu',weights_only=True),strict=True)
        model.cuda().eval()
        output=[]
        for offset in range(0,len(rows),2):
            items=rows[offset:offset+2]
            inputs=tokenizer([r['views'][str(n)] for r in items],padding=True,truncation=False,return_tensors='pt')
            if inputs['input_ids'].shape[1]>7999:
                raise ValueError('Unapproved input truncation')
            with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                logits=model(**inputs.to('cuda')).logits.float()
                margins=(logits[:,1]-logits[:,0]).cpu().tolist()
            for row,margin in zip(items,margins):
                output.append({k:v for k,v in row.items() if k!='views'}|dict(length=n,margin=margin))
        (result/f'predictions-{n}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in output))
        print('Scored calibration',n,flush=True)
        del model
        torch.cuda.empty_cache()
    (result/'receipt.json').write_text(json.dumps(dict(complete=True,rows=918,
        inputs_sha256=hashlib.sha256((root/'calibration-inputs.jsonl').read_bytes()).hexdigest(),
        checkpoint_sha256={str(n):hashlib.file_digest((root/f'best-{n}.pt').open('rb'),'sha256').hexdigest()
                           for n in config['lengths']}),indent=2))


if __name__=='__main__':
    main()
