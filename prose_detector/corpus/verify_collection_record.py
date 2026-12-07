"""Verify the public collection record without access to private human text."""
import argparse
from collections import Counter
import json
from pathlib import Path
from prose_detector.corpus.collect_fixed_plan import REPO_ROOT,VERSION,QUOTAS,jl,sha

def verify_record(folder):
    frozen=json.loads((folder/'freeze.json').read_text(encoding='utf-8'))
    addendum=json.loads((folder/'metadata-addendum.json').read_text(encoding='utf-8'))
    if sha((folder/'freeze.json').read_bytes())!=addendum['base_freeze_sha256']:raise ValueError('Base freeze changed')
    if addendum['private_humans_sha256']!=frozen['private_humans_sha256']:raise ValueError('Labels reference different human text')
    if sha((folder/addendum['labels_file']).read_bytes())!=addendum['labels_sha256']:raise ValueError('Sample labels changed')
    for name,digest in frozen['files'].items():
        if sha((folder/name).read_bytes())!=digest:raise ValueError('Frozen metadata changed: '+name)
    index=jl(folder/'human-index.jsonl');labels=jl(folder/addendum['labels_file'])
    by_id={r['excerpt_id']:r for r in labels}
    if len(index)!=1000 or len(labels)!=1000 or len(by_id)!=1000 or set(by_id)!={r['excerpt_id'] for r in index}:raise ValueError('Label/index cardinality or IDs differ')
    joined=[]
    for row in index:
        label=by_id[row['excerpt_id']]
        if any(label[k]!=row[k] for k in ['period','split','selected_text_sha256']):raise ValueError('Sample label identity mismatch')
        if 'genre' not in label:raise ValueError('Missing per-sample genre')
        joined.append({**row,'genre':label['genre']})
    observed=Counter((r['genre'],r['allocation_cell']) for r in joined)
    if observed!=Counter({(g,c):n for g,cells in QUOTAS.items() for c,n in cells.items()}):raise ValueError('Genre/source allocations differ')
    for key,field in [('genre_counts','genre'),('period_counts','period'),('partition_counts','split')]:
        if dict(Counter(r[field] for r in joined))!=frozen['cohort_validation'][key]:raise ValueError('Record totals differ: '+key)
    return {'collection_id':VERSION,'public_record_verified':True,'human_count':1000,'remaining_acquisition':0,
            'genre_counts':dict(Counter(r['genre'] for r in joined)),
            'partition_counts':dict(Counter(r['split'] for r in joined)),
            'scope':'Public metadata/label/hash consistency; source reconstruction is the separate private verifier.'}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--collection',type=Path,default=REPO_ROOT/'data/collections'/VERSION)
    args=ap.parse_args();print(json.dumps(verify_record(args.collection),indent=2))

if __name__=='__main__':main()
