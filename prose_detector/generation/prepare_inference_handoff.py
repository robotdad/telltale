"""Prepare bounded train-only requests and a separate local review answer key."""
import hashlib
import json
from prose_detector.common.storage import ROOT
from prose_detector.generation.structured_generation_briefs import pilot_rows

def main():
    root=ROOT/'experiments/substantive-v3/frozen'
    humans=pilot_rows([json.loads(line) for line in (root/'humans.jsonl').read_text().splitlines()])
    assert len(humans)==25 and all(row['split']=='train' for row in humans)
    assignments={row['parent_id']:row for row in (json.loads(line) for line in (root/'approved-generation-briefs.jsonl').read_text().splitlines())}
    out=root.parent/'inference-handoff';out.mkdir(exist_ok=False)
    briefing=[{'id':row['id'],'genre':row['genre'],'subgenre':row.get('subgenre'),'text':row['text']} for row in humans]
    generation=[{'id':row['id'],'genre':row['genre'],'assignment':assignments[row['id']]['assignment']} for row in humans]
    screening=[];answer_key=[]
    for family in ['qwen','llama']:
        pairs=[json.loads(line) for line in (root/f'pilot-review-{family}-v4.jsonl').read_text().splitlines()]
        labels={row['parent_id']:row for row in (json.loads(line) for line in (root/f'pilot-comparability-{family}-v4.jsonl').read_text().splitlines())}
        for pair in pairs:
            label=labels[pair['parent_id']]
            assert pair['generated_sha256']==label['generated_sha256']
            screening.append({'id':family+'::'+pair['parent_id'],'reference':pair['human_text'],'candidate':pair['generated_text']})
            answer_key.append({'id':family+'::'+pair['parent_id'],'accepted':label['accepted'],'reason':label['reason'],
                'provenance':'Assistant full-pair review; not independent human annotation'})
    manifest={'purpose':'Bounded larger-model preparation pilot; no classifier training or final-test exposure',
        'maximum_initial_requests':100,'classification_models_unchanged':True,'files':{}}
    for name,rows in [('briefing-inputs',briefing),('generation-inputs',generation),('screen-inputs',screening),('LOCAL-ONLY-screen-answer-key',answer_key)]:
        body=''.join(json.dumps(row)+'\n' for row in rows).encode();(out/(name+'.jsonl')).write_bytes(body)
        manifest['files'][name+'.jsonl']={'rows':len(rows),'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2))

if __name__=='__main__':main()
