"""Expose every pilot pair for actual assistant reading, without approving it."""
import argparse
import hashlib
import json
from prose_detector.common.storage import ROOT
from prose_detector.generation.structured_generation_briefs import pilot_rows
from prose_detector.generation.generate_matched_study import load_assignments

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--family',choices=['qwen','llama'],required=True);args=parser.parse_args()
    root=ROOT/'experiments/substantive-v3/frozen'
    humans=load_assignments(root,pilot_rows([json.loads(line) for line in (root/'humans.jsonl').read_text().splitlines()]))
    accepted={};failed=0
    for line in (root/'generation-pilot-v4'/f'{args.family}.jsonl').read_text().splitlines():
        row=json.loads(line)
        if row['validation']['accepted_automatically']:accepted.setdefault(row['parent_id'],row)
        else:failed+=1
    pairs=[];missing=[]
    for human in humans:
        record=accepted.get(human['id'])
        if not record:missing.append(human['id']);continue
        pairs.append({'parent_id':human['id'],'genre':human['genre'],'subgenre':human.get('subgenre'),
            'human_text':human['text'],'brief':human['brief'],'family':args.family,
            'generated_text':record['result']['text'],
            'generated_sha256':hashlib.sha256(record['result']['text'].encode()).hexdigest()})
    (root/f'pilot-review-{args.family}-v4.jsonl').write_text(''.join(json.dumps(pair)+'\n' for pair in pairs))
    print(json.dumps({'family':args.family,'pairs':len(pairs),'rejected_attempts':failed,'missing':missing},indent=2))

if __name__=='__main__':main()
