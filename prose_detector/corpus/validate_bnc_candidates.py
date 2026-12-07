"""Verify every selected BNC span and screen cross-corpus lexical duplication."""
from collections import Counter, defaultdict
from itertools import combinations
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from prose_detector.corpus.build_corpus_v3 import norm, sha
from prose_detector.common.storage import ROOT, check

def main():
    folder = ROOT/'corpus/bnc'
    rows = [json.loads(l) for l in (folder/'review-candidates.jsonl').read_text().splitlines()]
    bymember = defaultdict(list)
    for row in rows:
        bymember[row['archive_member']].append(row)
    seen = set()
    with zipfile.ZipFile(folder/'2554.zip') as archive:
        for member, candidates in bymember.items():
            raw = archive.read(member)
            digest = hashlib.sha256(raw).hexdigest()
            root = ET.fromstring(raw).find('wtext')
            sentences = [(s.get('n'), ' '.join(''.join(s.itertext()).split())) for s in root.iter('s')]
            positions = {key:i for i,(key,text) in enumerate(sentences)}
            assert len(positions) == len(sentences)
            used = set()
            for row in candidates:
                assert row['source_sha256'] == digest
                first,last = (positions[s] for s in row['sentence_ids_inclusive'])
                assert first <= last
                span = set(range(first,last+1))
                assert not used.intersection(span)
                used.update(span)
                assert ' '.join(text for _,text in sentences[first:last+1]) == row['text']
                assert row['normalized_sha256'] == sha(norm(row['text']))
                assert row['normalized_sha256'] not in seen
                seen.add(row['normalized_sha256'])
                assert row['label'] is None and row['split'] is None
    for field in ['author_component','work_id']:
        assert max(Counter(row[field] for row in rows).values()) <= 5
    oanc = [json.loads(l) for l in (ROOT/'corpus/substantive-v3/review-manifest.jsonl').read_text().splitlines()]
    allrows = oanc + rows
    shingles = []; inverted = defaultdict(list)
    for i,row in enumerate(allrows):
        words = re.findall(r'\w+',norm(row['text']))
        values = set(tuple(words[n:n+5]) for n in range(len(words)-4))
        shingles.append(values)
        for value in values:
            inverted[value].append(i)
    intersections = Counter()
    for indices in inverted.values():
        for pair in combinations(indices,2):
            intersections[pair] += 1
    flags = []
    for (a,b),count in intersections.items():
        denominator = min(len(shingles[a]),len(shingles[b]))
        if denominator and count/denominator >= .8:
            flags.append({'passages':[allrows[a]['passage_id'],allrows[b]['passage_id']],
                'five_word_shingle_overlap':count/denominator})
    receipt = {'bnc_passages_verified':len(rows),'bnc_source_members_verified':len(bymember),
        'combined_candidates':len(allrows),'lexical_duplicate_flags':flags,
        'screen':'At least 80% of the smaller five-word-shingle set shared; not a semantic duplicate guarantee',
        'labels_approved':False,'remaining':['Passage review','Original publication dates','Author aliases','Genre assignment'],
        'storage':check()}
    (folder/'candidate-integrity-receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))

if __name__ == '__main__':
    main()
