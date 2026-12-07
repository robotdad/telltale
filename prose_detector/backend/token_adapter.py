"""Versioned Ettin token model; imports CUDA/model libraries only when instantiated."""
from pathlib import Path

from .adapters import checkpoint
from .token_scanner import token_words


def create_model(spec,from_passage=False):
    import torch
    from transformers import AutoConfig,AutoModel,AutoModelForSequenceClassification
    cfg=AutoConfig.from_pretrained(spec['backbone'],revision=spec['revision'],cache_dir=spec['cache_dir'],local_files_only=True);cfg._attn_implementation='sdpa'
    if from_passage:
        cfg.num_labels=2;classifier=AutoModelForSequenceClassification.from_config(cfg)
        classifier.load_state_dict(torch.load(spec['initial_checkpoint'],map_location='cpu',weights_only=True),strict=True)
        encoder=classifier.base_model
    else:encoder=AutoModel.from_config(cfg)
    class TokenModel(torch.nn.Module):
        def __init__(self):
            super().__init__();self.encoder=encoder;self.token_head=torch.nn.Linear(cfg.hidden_size,2)
        def forward(self,**batch):return self.token_head(self.encoder(**batch).last_hidden_state)
    if from_passage:torch.manual_seed(42)
    model=TokenModel().float()
    if not from_passage:model.load_state_dict(torch.load(checkpoint(spec),map_location='cpu',weights_only=True),strict=True)
    return model


def predict_words(model,tokenizer,texts,batch_size=8):
    import torch
    result=[]
    for start in range(0,len(texts),batch_size):
        selected=texts[start:start+batch_size];encoded=tokenizer(selected,padding=True,truncation=False,return_offsets_mapping=True,return_tensors='pt');offsets=encoded.pop('offset_mapping').tolist()
        if encoded['input_ids'].shape[1]>7999:raise ValueError('Token evidence exceeds retained context')
        with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):logits=model(**encoded.to('cuda')).float().cpu()
        probs=logits.double().softmax(-1)[:,:,1].tolist()
        result += [token_words(text,off,score) for text,off,score in zip(selected,offsets,probs)]
    return result


class TokenEttinAdapter:
    def __init__(self,spec):
        import torch
        from transformers import AutoTokenizer
        torch.set_num_threads(8);self.spec=spec;self.tokenizer=AutoTokenizer.from_pretrained(spec['backbone'],revision=spec['revision'],cache_dir=spec['cache_dir'],local_files_only=True)
        self.model=create_model(spec).cuda().eval()
    def predict_words(self,texts):return predict_words(self.model,self.tokenizer,texts,self.spec.get('batch_size',8))
    def close(self):
        import torch
        del self.model;torch.cuda.empty_cache()
