"""Inference-only adapters for retained checkpoints; no training or downloads."""
from pathlib import Path
import json
import sqlite3

from .registry import file_sha
from .scanner import digest


def feature_connection(path):
    # The backend lock serializes prediction and adapter lifetime; successive
    # HTTP requests and final close can nevertheless run on different threads.
    return sqlite3.connect(path,check_same_thread=False)


def checkpoint(spec):
    path=Path(spec['checkpoint'])
    if file_sha(path)!=spec['checkpoint_sha256']:raise ValueError('Retained checkpoint hash mismatch: '+spec['id'])
    return path


class EttinAdapter:
    def __init__(self,spec):
        import torch
        from transformers import AutoConfig,AutoModelForSequenceClassification,AutoTokenizer
        self.torch=torch;self.spec=spec;torch.set_num_threads(8)
        path=checkpoint(spec)
        kwargs=dict(revision=spec['revision'],cache_dir=spec['cache_dir'],local_files_only=True)
        self.tokenizer=AutoTokenizer.from_pretrained(spec['backbone'],**kwargs)
        cfg=AutoConfig.from_pretrained(spec['backbone'],**kwargs);cfg.num_labels=2;cfg._attn_implementation='sdpa'
        self.model=AutoModelForSequenceClassification.from_config(cfg)
        self.model.load_state_dict(torch.load(path,map_location='cpu',weights_only=True),strict=True)
        self.model.cuda().eval()

    def predict(self,texts):
        result=[];torch=self.torch
        for i in range(0,len(texts),self.spec.get('batch_size',8)):
            encoded=self.tokenizer(texts[i:i+self.spec.get('batch_size',8)],padding=True,truncation=False,return_tensors='pt')
            if encoded['input_ids'].shape[1]>7999:raise ValueError('Window exceeds retained Ettin context; no truncation applied')
            with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                result+=self.model(**encoded.to('cuda')).logits.float().softmax(-1)[:,1].cpu().tolist()
        return result

    def close(self):
        del self.model
        self.torch.cuda.empty_cache()


class GemmaAdapter:
    def __init__(self,spec):
        import torch
        from transformers import AutoTokenizer
        self.torch=torch;self.spec=spec;self.model=None;torch.set_num_threads(8)
        self.path=Path(spec['backbone_path'])
        self.tokenizer=AutoTokenizer.from_pretrained(self.path,local_files_only=True)
        self.head=torch.nn.Linear(2816,2)
        self.head.load_state_dict(torch.load(checkpoint(spec),map_location='cpu',weights_only=True),strict=True)
        self.head.eval()
        self.features=feature_connection(spec['feature_cache'])
        self.features.execute('CREATE TABLE IF NOT EXISTS features (identity TEXT,text_hash TEXT,vector BLOB,PRIMARY KEY(identity,text_hash))')
        self.feature_identity=digest(spec['backbone']+'@'+spec['revision']+'|last-token-bf16|encoder-layout-v2')

    def load(self):
        if self.model is not None:return
        from accelerate import init_empty_weights
        from safetensors import safe_open
        from transformers import Gemma4TextConfig,Gemma4TextModel
        cfg=Gemma4TextConfig(**json.loads((self.path/'config.json').read_text(encoding='utf-8'))['text_config'])
        cfg.use_cache=False;cfg._attn_implementation='sdpa'
        with init_empty_weights(include_buffers=False):model=Gemma4TextModel(cfg)
        state={};index=json.loads((self.path/'model.safetensors.index.json').read_text(encoding='utf-8'))['weight_map']
        for filename in sorted(set(index.values())):
            with safe_open(self.path/filename,framework='pt',device='cpu') as source:
                for key in source.keys():
                    if key.startswith('model.language_model.'):
                        state[key.removeprefix('model.language_model.')]=source.get_tensor(key)
        model.load_state_dict(state,strict=True,assign=True);del state
        self.model=model.cuda().requires_grad_(False).eval();self.capacity=cfg.max_position_embeddings

    def predict(self,texts):
        import numpy as np
        torch=self.torch;result=[]
        for text in texts:
            key=digest(text)
            cached=self.features.execute('SELECT vector FROM features WHERE identity=? AND text_hash=?',(self.feature_identity,key)).fetchone()
            if cached:
                vector=torch.from_numpy(np.frombuffer(cached[0],dtype=np.float32).copy()).reshape(1,-1)
            else:
                self.load()
                encoded=self.tokenizer(text,truncation=False)['input_ids']
                if len(encoded)>self.capacity:raise ValueError('Window exceeds retained Gemma context; no truncation applied')
                tokens=torch.tensor([encoded],device='cuda')
                with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
                    vector=self.model(input_ids=tokens,attention_mask=torch.ones_like(tokens),use_cache=False).last_hidden_state[:,-1].float().cpu()
                self.features.execute('INSERT OR REPLACE INTO features VALUES (?,?,?)',(self.feature_identity,key,vector.numpy().tobytes()))
                self.features.commit()
            with torch.inference_mode():result.append(float(self.head(vector).softmax(-1)[0,1]))
        return result

    def close(self):
        if self.model is not None:del self.model;self.model=None
        self.features.close();self.torch.cuda.empty_cache()
