"""Materialize directly source-checked assignments without changing human splits."""
import hashlib
import json
from prose_detector.common.storage import ROOT

def main():
    root=ROOT/'experiments/substantive-v3/frozen'
    humans={r['id']:r for r in (json.loads(line) for line in (root/'humans.jsonl').read_text().splitlines())}
    records={}
    for path in sorted(root.glob('assistant-briefs-*.jsonl')):
        for line in path.read_text(encoding='utf-8').splitlines():
            record=json.loads(line);human=humans[record['parent_id']]
            assert record['approved'] is True
            assert record['source_sha256']==hashlib.sha256(human['text'].encode()).hexdigest()
            assert 40<=len(record['assignment'].split())<=160
            if record['parent_id'] in records:
                assert records[record['parent_id']]['assignment']==record['assignment'], 'Conflicting approved assignments'
            records[record['parent_id']]=record
    path=root/'approved-generation-briefs.jsonl'
    path.write_text(''.join(json.dumps(records[key])+'\n' for key in sorted(records)),encoding='utf-8')
    print(json.dumps({'approved_assignments':len(records),'human_cohort':len(humans),
        'complete':len(records)==len(humans),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}))

if __name__=='__main__':main()
