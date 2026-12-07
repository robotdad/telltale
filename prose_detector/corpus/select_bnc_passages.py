"""Select review candidates, preserving sentence IDs; never auto-approve labels."""
from prose_detector.common.paths import CONFIG_DIR
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
import argparse
from prose_detector.corpus.build_corpus_v3 import Groups, norm, sha
from prose_detector.common.storage import ROOT, check
from prose_detector.common.author_identity import link_names,key as identity_key

def genre(row):
    classes = row['classifications']
    if 'W fict prose' in classes:
        return 'fiction'
    if 'W biography' in classes:
        return 'biography_requires_genre_review'
    if any(c.startswith('W nonAc:') for c in classes):
        return 'expository'
    if 'W letters personal' in classes:
        return 'correspondence'
    return None

def author_key(name):
    return ' '.join(sorted(re.findall(r'\w+', norm(name))))

def unresolved_author(name):
    value = norm(name).strip(' .')
    return not value or value in {'et al','et alii','various','unknown','anonymous'}

def segments(root):
    segment = []
    def walk(node, excluded=False):
        excluded = excluded or node.tag in {'head', 'bibl', 'note', 'table', 'quote'}
        if node.tag == 's':
            bad = excluded or any(n.tag in {'gap','unclear','trunc'} for n in node.iter())
            text = ' '.join(''.join(node.itertext()).split())
            yield None if bad or '\ufffd' in text else (node.get('n'), text)
        else:
            for child in node:
                yield from walk(child, excluded)
    for sentence in walk(root):
        if sentence is None:
            if segment:
                yield segment
            segment = []
        else:
            segment.append(sentence)
    if segment:
        yield segment

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--reserve-extra',type=int,default=0)
    args=parser.parse_args()
    if not 0<=args.reserve_extra<=100:raise ValueError('Reserve expansion must be between 0 and 100 per genre')
    check(35*1024**2, 'corpus')
    folder = ROOT/'corpus/bnc'
    rows = [json.loads(l) for l in (folder/'document-inventory.jsonl').read_text().splitlines()]
    targets = {'fiction':700, 'biography_requires_genre_review':300, 'expository':145, 'correspondence':100}
    if args.reserve_extra:
        for kind in ['fiction','expository']:targets[kind]+=args.reserve_extra
    groups = Groups()
    consumed = []
    for name in ['contemporary-v1/human-manifest.json','generalization-v2/frozen-manifest.json']:
        consumed.extend(json.loads((ROOT/'experiments'/name).read_text()))
    blocked_names = {author_key(a) for r in consumed for a in r['author_ids']}
    all_names=[a['name'] for row in rows for a in row['authors'] if not unresolved_author(a['name'])]
    link_names(groups,all_names)
    aliases = {}
    for row in rows:
        keys = ['author:'+norm(a['name']) for a in row['authors'] if not unresolved_author(a['name'])]
        if keys and any(row['titles']):
            work = 'work:'+norm('|'.join(row['titles']))
            for key in keys:
                groups.union(key,'author:'+identity_key(key[len('author:'):]))
                groups.union(keys[0],key)
                groups.union(key,work)
                alias = author_key(key[len('author:'):])
                if alias in aliases:
                    groups.union(key,aliases[alias])
                aliases[alias] = key
            for author in row['authors']:
                if author.get('id') and not unresolved_author(author['name']):
                    groups.union('author:'+norm(author['name']), 'bnc-author-id:'+author['id'])
    for alias_group in json.loads((CONFIG_DIR / 'author_aliases.json').read_text()):
        linked = [aliases[author_key(name)] for name in alias_group['names'] if author_key(name) in aliases]
        for key in linked[1:]:
            groups.union(linked[0],key)
    blocked_components = {groups.find(key) for alias,key in aliases.items() if alias in blocked_names}
    counts = Counter(); author_counts = Counter(); work_counts = Counter(); selected = []; hashes = set()
    skipped = Counter()
    with zipfile.ZipFile(folder/'2554.zip') as archive:
        for row in sorted(rows, key=lambda r: sha(r['document_id']+'bnc-v3')):
            kind = genre(row)
            if not kind or counts[kind] >= targets[kind] or not row['authors'] or not any(row['titles']):
                continue
            names = [norm(a['name']) for a in row['authors']]
            if any(unresolved_author(n) for n in names):
                skipped['unresolved author'] += 1; continue
            if any('bookworm' in norm(title) for title in row['titles']):
                skipped['adapted reader reserved for a separate stratum'] += 1; continue
            years = [int(c['date'][:4]) for c in row['creation'] if re.match(r'^(?:19|20)\d{2}', c.get('date',''))]
            if not years or min(years)<1945 or max(years)>2021:
                skipped['missing or out-of-window publication year'] += 1; continue
            component = groups.find('author:'+names[0])
            if component in blocked_components:
                skipped['author component consumed by earlier experiments'] += 1; continue
            work = norm('|'.join(row['titles']))
            if author_counts[component]>=5 or work_counts[work]>=5:
                continue
            raw = archive.read(row['archive_member'])
            assert hashlib.sha256(raw).hexdigest() == row['raw_sha256']
            root = ET.fromstring(raw).find('wtext')
            candidates = []
            for segment in segments(root):
                offset = 0
                while offset < len(segment):
                    end = offset; words = 0
                    while end < len(segment) and words < 180:
                        words += len(segment[end][1].split()); end += 1
                    if 150 <= words <= 300:
                        text = ' '.join(s[1] for s in segment[offset:end])
                        candidates.append((segment[offset][0], segment[end-1][0], text))
                    offset = end
            for start,end,text in sorted(candidates,key=lambda x: sha(row['document_id']+str(x[0]))):
                if counts[kind]>=targets[kind] or author_counts[component]>=5 or work_counts[work]>=5:
                    break
                digest = sha(norm(text))
                if digest in hashes:
                    continue
                hashes.add(digest)
                selected.append({'passage_id': 'bnc-'+sha(row['document_id']+str(start))[:20],
                    'document_id': row['document_id'], 'source': 'BNC', 'archive_member': row['archive_member'],
                    'source_sha256': row['raw_sha256'], 'sentence_ids_inclusive':[start,end],
                    'authors': row['authors'], 'author_component':sha(component)[:20],
                    'work_id':sha(work)[:20], 'titles': row['titles'], 'publishers': row['publishers'],
                    'date_evidence':row['date_evidence'], 'creation_evidence':row['creation'],
                    'temporal_basis':'BNC creation metadata; corpus manual specifies first publication for imaginative texts',
                    'genre_provisional':kind,
                    'text':text, 'normalized_sha256':digest, 'rights_notice':row['rights_notice'],
                    'transformation':'BNC sentence itertext, whitespace collapse, sentence boundary join; excluded heading/note/table/quote and gap segments',
                    'audit_status':'pending passage, author alias, date and genre review', 'label':None,'split':None})
                counts[kind]+=1; author_counts[component]+=1; work_counts[work]+=1
    prefix='expanded-' if args.reserve_extra else ''
    (folder/(prefix+'review-candidates.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in selected))
    summary = {'selected':len(selected),'provisional_genres':dict(counts),
        'author_components':len(author_counts),'works':len(work_counts),'skipped':dict(skipped),
        'training_ready':False,'cross_corpus_alias_and_near_duplicate_checks':'pending',
        'note':'Biography candidates do not automatically satisfy the essays/memoir quota. Temporal screen uses BNC creation metadata rather than edition dates; unresolved date exceptions remain subject to review.'}
    (folder/(prefix+'selection-summary.json')).write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))

if __name__ == '__main__':
    main()
