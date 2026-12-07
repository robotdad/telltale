"""Offline preflight of the encoder text boundary across the pinned study views."""
import argparse
from collections import Counter, defaultdict
import json

from prose_detector.common.paths import LOCAL_DATA, REPO_ROOT
from prose_detector.corpus.audit_prose_layout import audit
from prose_detector.experiments.cpu_controls import CONFIG, digest, normalize, views_for
from prose_detector.generation.close_collection import lines
from prose_detector.generation.freeze_generated import DEST, verify as verify_generated
from prose_detector.models.encoder_input import INPUT_POLICY, canonical_text


def frozen_views(protocol):
    humans = LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl'
    human_manifest = REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json'
    for path,kind in [(human_manifest,'human'),(DEST/'freeze.json','generated')]:
        if digest(path.read_bytes()) != protocol[kind+'_freeze_sha256']:
            raise ValueError('Unrecognized '+kind+' freeze')
    if digest(humans.read_bytes()) != json.loads(human_manifest.read_text())['private_humans_sha256']:
        raise ValueError('Private human freeze mismatch')
    verify_generated(DEST)
    for r in lines(humans):
        views = views_for(r,r['text'],True,protocol['lengths']) if r['variants'] else {'whole':r['text']}
        yield 'human', r['split'], views
    by_folder = defaultdict(list)
    for r in lines(DEST/'generated-index.jsonl'):
        by_folder[r['private_receipt_dir']].append(r)
    for folder,rows in by_folder.items():
        parents = {r['custom_id']:r['text'] for r in lines(LOCAL_DATA/folder/'outputs.jsonl')}
        for r in rows:
            a,b = r['character_offsets']
            text = parents[r['custom_id']][a:b]
            if digest(text.encode())!=r['sha256']:
                raise ValueError('Generated root mismatch')
            views = views_for(r,text,False,protocol['lengths']) if r['views'] else {'whole':text}
            yield 'generated',r['split'],views


def preflight():
    counts = defaultdict(Counter)
    seen = {}
    for origin,split,views in frozen_views(json.loads(CONFIG.read_text())):
        for text in views.values():
            clean = canonical_text(text)
            rewrapped = '\r\n\t'.join(text.split())
            if not clean or canonical_text(rewrapped)!=clean or canonical_text(clean)!=clean or ' '.join(clean.split())!=clean:
                raise ValueError('Encoder input violates layout invariance')
            partition = 'challenge' if split in ('challenge_test','source_challenge') else split
            key = digest(clean.encode())
            if seen.setdefault(key,partition)!=partition:
                raise ValueError('Canonical text crosses frozen partitions')
            counts[origin]['views_checked'] += 1
            counts[origin]['different_from_cpu_layout_condition'] += normalize(text)!=clean
            if split=='development':
                counts[origin]['development_views'] += 1
                counts[origin]['development_different_from_cpu_layout_condition'] += normalize(text)!=clean
    return dict(policy=INPUT_POLICY, source_audit=audit(), encoder_preflight=counts,
                passed=True, models_loaded=0, predictions=0)


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(preflight(),indent=2,sort_keys=True))
