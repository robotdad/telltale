"""Three normalized Ettin length arms with fixed weights and development selection."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import time

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2)+'\n')
    temporary.replace(path)


def scores(rows):
    by_genre = defaultdict(list)
    for row in rows:
        by_genre[row['genre']].append(row)
    result = {}
    for genre, items in by_genre.items():
        human = [r for r in items if r['label']==0]
        generated = [r for r in items if r['label']==1]
        fp = sum(r['score']>=.5 for r in human)
        tp = sum(r['score']>=.5 for r in generated)
        result[genre] = dict(humans=len(human),generated=len(generated),false_positives=fp,
                             true_positives=tp,balanced_accuracy=((1-fp/len(human))+tp/len(generated))/2)
    return dict(by_genre=result,macro_ba=sum(r['balanced_accuracy'] for r in result.values())/len(result),
                false_positives=sum(r['false_positives'] for r in result.values()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    args = parser.parse_args()
    root = args.root
    config = json.loads((root/'run-config.json').read_text())
    data = [json.loads(line) for line in (root/'inputs.jsonl').read_text().splitlines()]
    torch.set_num_threads(8)
    tokenizer = AutoTokenizer.from_pretrained(config['model'],revision=config['revision'],
                                              cache_dir=str(root/'cache'))
    output = root/'results'
    output.mkdir(exist_ok=True)
    progress = dict(state='tokenizing',config=config,torch=torch.__version__,gpu=torch.cuda.get_device_name())
    save(output/'progress.json',progress)
    all_results = []
    started = time.monotonic()
    for length in config['lengths']:
        random.seed(42)
        np.random.seed(42)
        torch.manual_seed(42)
        encoded = []
        for row in data:
            text = row['views'][str(length)]
            tokens = tokenizer(text,truncation=False)['input_ids']
            if len(tokens)>7999:
                raise ValueError('Long input requires an explicit aggregation amendment')
            encoded.append(tokens)
        train = [i for i,r in enumerate(data) if r['split']=='train']
        dev = [i for i,r in enumerate(data) if r['split']=='development']
        # The pretrained checkpoint supplies the entire encoder. A new binary head is seeded above.
        model = AutoModelForSequenceClassification.from_pretrained(
            config['model'],revision=config['revision'],num_labels=2,
            cache_dir=str(root/'cache'),attn_implementation='sdpa').cuda()
        optimizer = torch.optim.AdamW(model.parameters(),lr=config['learning_rate'],weight_decay=.01)
        best = None
        for epoch in range(1,4):
            model.train()
            order = train.copy()
            random.Random(42+epoch).shuffle(order)
            optimizer.zero_grad(set_to_none=True)
            total_loss = 0
            tokens_seen = 0
            epoch_start = time.monotonic()
            for group_start in range(0,len(order),config['effective_batch']):
                group = order[group_start:group_start+config['effective_batch']]
                for offset in range(0,len(group),config['microbatch']):
                    indices = group[offset:offset+config['microbatch']]
                    batch = tokenizer.pad({'input_ids':[encoded[i] for i in indices]},return_tensors='pt').to('cuda')
                    labels = torch.tensor([data[i]['label'] for i in indices],device='cuda')
                    weights = torch.tensor([data[i]['weight'] for i in indices],device='cuda')
                    with torch.autocast('cuda',dtype=torch.bfloat16):
                        logits = model(**batch).logits.float()
                        loss = (torch.nn.functional.cross_entropy(logits,labels,reduction='none')*weights).sum()/len(group)
                    loss.backward()
                    total_loss += float(loss.detach())*len(group)
                    tokens_seen += sum(len(encoded[i]) for i in indices)
                torch.nn.utils.clip_grad_norm_(model.parameters(),1)
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                if group_start%320==0:
                    elapsed = time.monotonic()-epoch_start
                    progress.update(state='training',length=length,epoch=epoch,examples=group_start+len(group),
                                    train_units=len(train),tokens_per_second=tokens_seen/max(1,elapsed),
                                    elapsed_seconds=time.monotonic()-started)
                    save(output/'progress.json',progress)
            model.eval()
            predictions = []
            with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                for offset in range(0,len(dev),config['microbatch']):
                    indices = dev[offset:offset+config['microbatch']]
                    batch = tokenizer.pad({'input_ids':[encoded[i] for i in indices]},return_tensors='pt').to('cuda')
                    probs = model(**batch).logits.float().softmax(-1)[:,1].cpu().tolist()
                    for i,prob in zip(indices,probs):
                        predictions.append({k:v for k,v in data[i].items() if k not in ('views','weight')} |
                                           dict(score=prob,length=length,epoch=epoch))
            result = dict(length=length,epoch=epoch,seconds=time.monotonic()-epoch_start,
                          tokens=tokens_seen,loss=total_loss/len(train),**scores(predictions))
            all_results.append(result)
            save(output/'metrics.json',all_results)
            key = result['macro_ba'],-result['false_positives']
            if best is None or key>best:
                best = key
                torch.save(model.state_dict(),root/f'best-{length}.pt')
                save(output/f'best-{length}.json',result)
                with (output/f'predictions-{length}.jsonl').open('w') as stream:
                    for row in predictions:
                        stream.write(json.dumps(row)+'\n')
            print(json.dumps(result),flush=True)
        del model,optimizer
        torch.cuda.empty_cache()
    progress.update(state='complete',elapsed_seconds=time.monotonic()-started)
    save(output/'progress.json',progress)


if __name__=='__main__':
    main()
