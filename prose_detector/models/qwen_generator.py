"""Local Qwen generation with pinned weights, native template, and timing."""
import os
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
os.environ['USE_HUB_KERNELS']='0'
import json
import time
from prose_detector.common.storage import ROOT

class QwenGenerator:
    def __init__(self):
        import torch
        from transformers import AutoTokenizer,Qwen3_5ForConditionalGeneration
        path=ROOT/'models/qwen3.5-2b'
        self.tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True)
        self.model=Qwen3_5ForConditionalGeneration.from_pretrained(path,local_files_only=True,
            dtype=torch.bfloat16,attn_implementation='sdpa',use_kernels=False).to('cuda').eval()

    def generate(self,prompt,seed,max_tokens=450,temperature=.7):
        import torch
        torch.manual_seed(seed)
        rendered=self.tokenizer.apply_chat_template([{'role':'user','content':prompt}],
            tokenize=False,add_generation_prompt=True,enable_thinking=False)
        inputs=self.tokenizer(rendered,return_tensors='pt').to('cuda')
        start=time.perf_counter()
        with torch.inference_mode():
            output=self.model.generate(**inputs,max_new_tokens=max_tokens,do_sample=True,
                temperature=temperature,top_p=.9,use_cache=True)
        torch.cuda.synchronize()
        count=inputs['input_ids'].shape[1]
        tokens=output[0,count:]
        text=self.tokenizer.decode(tokens,skip_special_tokens=True)
        return {'text':text,'seed':seed,'temperature':temperature,'top_p':.9,
            'max_tokens':max_tokens,'prompt_tokens':count,'generated_tokens':len(tokens),
            'finish':'length' if len(tokens)==max_tokens else 'stop',
            'wall_seconds':time.perf_counter()-start,'token_ids':tokens.cpu().tolist(),
            'model_revision':'15852e8c16360a2fea060d615a32b45270f8a8fc','enable_thinking':False}

if __name__=='__main__':
    model=QwenGenerator()
    result=model.generate('Write a single 180-word fictional scene: a lighthouse keeper finds a sealed letter while repairing a window during a storm. Use close third-person narration. Output only the scene.',42)
    out=ROOT/'experiments/generation-runtime/qwen-check.json'
    out.write_text(json.dumps({'purpose':'Runtime timing only, not detector performance or writing quality','result':result},indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in {'text','token_ids'}},indent=2))
