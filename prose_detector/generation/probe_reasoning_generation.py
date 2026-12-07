"""Train-only paired test of Qwen reasoning mode, without changing the briefs."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from prose_detector.generation.generate_matched_study import MODELS,generation_prompt,load_assignments,validate
from prose_detector.generation.structured_generation_briefs import pilot_rows
from prose_detector.models.local_llama_server import LlamaServer
from prose_detector.common.storage import ROOT

def main():
    root=ROOT/'experiments/substantive-v3/frozen'
    rows=load_assignments(root,pilot_rows([json.loads(line) for line in (root/'humans.jsonl').read_text().splitlines()]))
    path=root/'pilot-review-qwen-thinking-unrestricted.jsonl'
    with LlamaServer(MODELS['qwen'][0],parallel=4,thinking=True) as server,path.open('x',encoding='utf-8') as stream:
        def generate(row):
            seed=int(hashlib.sha256((row['id']+'qwen0').encode()).hexdigest()[:8],16)%2147483647
            prompt=generation_prompt(row).replace('Use new English wording in 200 to 240 words.',
                'Use new English wording in approximately 220 words. Do not calculate or list individual word counts.')
            result=server.generate(prompt,seed,max_tokens=4096,temperature=.8)
            return {'parent_id':row['id'],'genre':row['genre'],'subgenre':row.get('subgenre'),
                'human_text':row['text'],'brief':row['brief'],'family':'qwen-thinking',
                'generated_text':result['text'],'generated_sha256':hashlib.sha256(result['text'].encode()).hexdigest(),
                'result':result,'prompt':prompt,'validation':validate(result['text'],result['finish'],row['text']),
                'runtime_command':server.command,'model_sha256':MODELS['qwen'][1]}
        with ThreadPoolExecutor(max_workers=4) as executor:
            for index,record in enumerate(executor.map(generate,rows)):
                stream.write(json.dumps(record)+'\n');stream.flush()
                print(json.dumps({'processed':index+1,'valid':record['validation']['accepted_automatically']}),flush=True)

if __name__=='__main__':main()
