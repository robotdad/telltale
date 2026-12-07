"""Record an explicit planned/started/completed use of frozen excerpt IDs."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from prose_detector.common.paths import REPO_ROOT
from prose_detector.provenance.index_collection import rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-id',required=True)
    p.add_argument('--purpose',choices=['training','development','calibration','evaluation'],required=True)
    p.add_argument('--state',choices=['planned','started','completed','failed'],default='planned')
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--excerpt-ids',type=Path,required=True,help='JSON array of IDs; no text')
    p.add_argument('--ledger',type=Path,default=REPO_ROOT/'data/usage/length-v1-humans.jsonl')
    p.add_argument('--implementation',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():raise ValueError('Use a new receipt for each state transition')
    ids=json.loads(a.excerpt_ids.read_text(encoding='utf-8'))
    known={r['excerpt_id']:r for r in rows(a.ledger)}
    if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or x not in known for x in ids):
        raise ValueError('Run includes unregistered excerpt IDs')
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate run excerpt ID')
    result={'schema_version':1,'run_id':a.run_id,'purpose':a.purpose,'state':a.state,'recorded_at':datetime.now(timezone.utc).isoformat(),'manifest_sha256':hashlib.sha256(a.manifest.read_bytes()).hexdigest(),'implementation_sha256':hashlib.sha256(a.implementation.read_bytes()).hexdigest(),'excerpt_ids':ids,'groups':sorted({g for i in ids for g in known[i]['groups']}),'note':'User-recorded lifecycle state; link completion/prediction receipts for execution evidence'}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'run_id':a.run_id,'state':a.state,'excerpts':len(ids)}))


if __name__=='__main__':main()
