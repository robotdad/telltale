"""Offline tokenizer-only coverage audit. Never load model weights or train."""
import os
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
import json
from collections import defaultdict
from transformers import AutoTokenizer
from prose_detector.common.storage import ROOT
from prose_detector.review.review_collection import OUT,stats

def main():
    rows=[json.loads(l) for l in (OUT/'comparison-whitespace.jsonl').read_text(encoding='utf-8').splitlines()]
    paths={'ModernBERT':ROOT/'cache/huggingface/hub/models--answerdotai--ModernBERT-base/snapshots/8949b909ec900327062f0ebf497f51aef5e6f0c8',
        'Qwen3.5-2B':ROOT/'models/qwen3.5-2b','GLiNER2.5-Decide':ROOT/'models/gliner2.5-decide'}
    report={'model_weights_loaded':False,'training_started':False,'schema_overhead_included':False,
        'note':'Includes tokenizer special tokens, excludes decision label/schema overhead. GLiNER counts are a lower bound; no inference context extension tested.','models':{}}
    for name,path in paths.items():
        tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
        buckets=defaultdict(list)
        for start in range(0,len(rows),64):
            batch=rows[start:start+64]; items=[(r,v) for r in batch for v in r['variants']]
            lengths=[len(ids) for ids in tok([v['text'] for r,v in items],truncation=False,padding=False)['input_ids']]
            for (r,v),n in zip(items,lengths):buckets[(r['family'],v['target_words'])].append(n)
        report['models'][name]={f'{f}/{t}':{**stats(v),'over_512':sum(n>512 for n in v),'over_4096':sum(n>4096 for n in v)} for (f,t),v in buckets.items()}
        print(name,'max',max(max(v) for v in buckets.values()),flush=True)
    (OUT/'tokenizer-coverage.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

if __name__=='__main__':main()
