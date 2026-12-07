"""Score the locked internal and challenge views with the three retained checkpoints."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import torch
from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    root=parser.parse_args().root
    config=json.loads((root/'run-config.json').read_text())
    spec=json.loads((root/'locked-test-config.json').read_text())
    inputs=root/'locked-test-inputs.jsonl'
    if hashlib.sha256(inputs.read_bytes()).hexdigest()!=spec['inputs_sha256']:
        raise ValueError('Locked test input hash mismatch')
    rows=[json.loads(s) for s in inputs.read_text().splitlines()]
    if len(rows)!=2786 or any(r['split'] not in ('internal_test','source_challenge','challenge_test') for r in rows):
        raise ValueError('Test population mismatch')
    tokenizer=AutoTokenizer.from_pretrained(config['model'],revision=config['revision'],cache_dir=root/'cache')
    result=root/'locked-tests'
    result.mkdir(exist_ok=True)
    torch.set_num_threads(8)
    started=time.monotonic()
    for train_length in config['lengths']:
        model_config=AutoConfig.from_pretrained(config['model'],revision=config['revision'],cache_dir=root/'cache')
        model_config.num_labels=2
        model_config._attn_implementation='sdpa'
        model=AutoModelForSequenceClassification.from_config(model_config)
        checkpoint=root/f'best-{train_length}.pt'
        if hashlib.file_digest(checkpoint.open('rb'),'sha256').hexdigest()!=spec['checkpoint_sha256'][str(train_length)]:
            raise ValueError('Selected checkpoint changed')
        model.load_state_dict(torch.load(checkpoint,map_location='cpu',weights_only=True),strict=True)
        model.cuda().eval()
        for test_length in config['lengths']:
            output=result/f'predictions-{train_length}-{test_length}.jsonl'
            if output.exists():
                raise FileExistsError('Preserve existing test predictions')
            with output.with_suffix('.partial').open('w') as stream:
                for offset in range(0,len(rows),2):
                    items=rows[offset:offset+2]
                    tokens=tokenizer([r['views'][str(test_length)] for r in items],padding=True,truncation=False,return_tensors='pt')
                    if tokens['input_ids'].shape[1]>7999:
                        raise ValueError('Unapproved truncation')
                    with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                        logits=model(**tokens.to('cuda')).logits.float()
                        margins=(logits[:,1]-logits[:,0]).cpu().tolist()
                    for r,margin in zip(items,margins):
                        stream.write(json.dumps({k:v for k,v in r.items() if k!='views'}|
                                               dict(train_length=train_length,test_length=test_length,margin=margin))+'\n')
            output.with_suffix('.partial').rename(output)
            print('Scored locked cell',train_length,test_length,flush=True)
        del model
        torch.cuda.empty_cache()
    (result/'receipt.json').write_text(json.dumps(dict(complete=True,units=2786,cells=9,
              elapsed_seconds=time.monotonic()-started,inputs_sha256=spec['inputs_sha256']),indent=2)+'\n')


if __name__=='__main__':
    main()
