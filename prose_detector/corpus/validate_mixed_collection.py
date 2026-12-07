"""Read-only checks, metadata-only freeze and private pilot review preparation."""
import argparse
from collections import Counter,defaultdict
import csv
import io
import json
import re
import zipfile

from prose_detector.common.paths import LOCAL_DATA,REPO_ROOT,STUDY_ROOT
from prose_detector.corpus import expand_mixed_collection as expansion
from prose_detector.corpus import acquire_mixed as intake
from prose_detector.generation import mixed_text as generation
from prose_detector.generation.api_batches import sha,now
from prose_detector.review.generated_collection import save,save_lines

PRIVATE=LOCAL_DATA/'mixed-text-v1/humans-600-v1'
PUBLIC=REPO_ROOT/'data/collections/mixed-human-600-v1'


def shingles(text):
    tokens=re.findall(r"\w+(?:['’]\w+)*",text.casefold())
    return {' '.join(tokens[i:i+8]) for i in range(max(0,len(tokens)-7))}


def validate():
    rows=generation.read_lines(PRIVATE/'anchors.jsonl')
    spec_path=PRIVATE/'anchor-specs.jsonl'
    specs={r['unit_id']:r for r in generation.read_lines(spec_path if spec_path.exists() else expansion.ROOT/'reviewed-anchor-specs.jsonl')}
    assert len(rows)==len({r['unit_id'] for r in rows})==600
    assert Counter(r['genre'] for r in rows)==Counter({g:100 for g in expansion.GENRES})
    assert sum(r['year']>=1945 for r in rows)>=400
    original=json.loads((expansion.ROOT/'original-freeze-before.json').read_text())
    assert all(sha((REPO_ROOT/p).read_bytes())==digest for p,digest in original.items()),'Original freeze changed'
    groups,blocked=expansion.blocked_authors(a for r in rows for a in r['authors'] if not a.startswith('blogger-id:'))
    old=expansion.old_rows();old_blogs={a for r in old for a in r['authors'] if a.startswith('blogger-id:')}
    old_docs={r['document_id'] for r in old};old_works={r['work_id'] for r in old}
    group_splits={};author_counts=Counter();prose_authors=Counter();work_counts=Counter();intervals=defaultdict(list)
    source_ids={r['document_id'] for r in rows};source_receipts={};news_unknown=0
    with zipfile.ZipFile(STUDY_ROOT/'corpus/bnc/2554.zip') as archive:
        for ident in source_ids:
            folder=intake.ROOT/'sources'/sha(ident.encode())[:24]
            receipt=json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
            raw=(folder/'original').read_bytes();decoded=(folder/'text.txt').read_bytes()
            assert sha(raw)==receipt['raw_sha256'] and sha(decoded)==receipt['text_sha256']
            assert receipt['decision']['review_status']=='approved_source'
            locator=receipt.get('upstream_locator',{})
            if ident.startswith('bnc:'):
                assert archive.read(locator['member'])==raw
                assert expansion.bnc_text(raw)[0].encode()==decoded
            source_receipts[ident]=receipt
    # Validate every selected CSV text/record against the expanded saved upstream snapshot.
    blog_receipt=json.loads((intake.ROOT/'blogtext-prefix-128MiB-receipt.json').read_text())
    path=intake.ROOT/'blogtext-prefix-128MiB.csv.part';raw=path.read_bytes()
    assert sha(raw)==blog_receipt['sha256']
    wanted={int(d.rsplit(':',1)[1]):d for d in source_ids if d.startswith('blog-prefix-row:')}
    csv.field_size_limit(2**24)
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8',errors='ignore')),strict=True)
    verified_blogs=set()
    for index,record in enumerate(reader,1):
        if index in wanted:
            folder=intake.ROOT/'sources'/sha(wanted[index].encode())[:24]
            assert json.loads((folder/'original').read_bytes())==record
            assert (folder/'text.txt').read_bytes().decode()==record['text']
            verified_blogs.add(index)
        if index>=max(wanted,default=0):break
    assert verified_blogs==set(wanted)
    for row in rows:
        generation.checked_anchor(row)
        spec=specs[row['unit_id']];receipt=source_receipts[row['document_id']]
        folder=intake.ROOT/'sources'/sha(row['document_id'].encode())[:24]
        text=(folder/'text.txt').read_bytes().decode()
        for field in ('before','anchor','after'):
            a,b=row['offsets'][field]
            assert text[a:b]==row['text' if field=='anchor' else field]
        assert row['document_id'] not in old_docs and row['work_id'] not in old_works
        assert not re.search(r'\ufffd|\x00|\[OMITTED SOURCE GAP\]',row['text'])
        assert row['year']<=2021
        assert group_splits.setdefault(row['group'],row['split'])==row['split']
        natural=row['genre'] in ('poetry','correspondence')
        if not natural:assert 450<=len(row['text'].split())<=550
        if row['genre']=='correspondence' and not row['document_id'] in ('pg:886','pg:6876'):
            assert not re.search(r'(?m)^\s*TO [A-Z]',row['text']),'Cross-letter recipient heading: '+row['unit_id']
        keys=set()
        for author in row['authors']:
            if author.startswith('blogger-id:'):
                assert author not in old_blogs;k=author
            else:
                k=groups.find('author:'+expansion.key(author));assert k not in blocked
            keys.add(k)
            assert group_splits.setdefault(k,row['split'])==row['split']
        for k in keys:author_counts[k]+=1;prose_authors[k]+=not natural
        work_counts[row['work_id']]+=not natural
        a,b=row['offsets']['anchor']
        assert all(max(a,c)>=min(b,d) for c,d in intervals[row['document_id']])
        intervals[row['document_id']].append((a,b))
        news_unknown+=row['genre']=='journalism_reportage' and not row['authors']
    assert max(author_counts.values())<=5 and max(prose_authors.values())<=4 and max(work_counts.values())<=2
    # Compare each new anchor with all original units and earlier new anchors.
    sets=[shingles(r['text']) for r in old];inverted=defaultdict(set)
    for i,ss in enumerate(sets):
        for s in ss:inverted[s].add(i)
    duplicate_flags=[]
    for row in rows:
        ss=shingles(row['text']);hits=Counter(i for s in ss for i in inverted.get(s,()))
        for i,count in hits.items():
            fraction=count/max(1,min(len(ss),len(sets[i])))
            if fraction>=.8:duplicate_flags.append(dict(unit=row['unit_id'],other_index=i,containment=fraction))
        i=len(sets);sets.append(ss)
        for s in ss:inverted[s].add(i)
    assert not duplicate_flags,duplicate_flags
    summary=dict(collection_id=PUBLIC.name,validated_at=now(),units=600,postwar=sum(r['year']>=1945 for r in rows),
        genre_counts=dict(Counter(r['genre'] for r in rows)),genre_split_counts={g:dict(Counter(r['split'] for r in rows if r['genre']==g)) for g in expansion.GENRES},
        source_counts=dict(Counter(r['document_id'].split(':')[0] for r in rows)),source_documents=len(source_ids),
        author_groups=len(author_counts),leakage_groups=len({r['group'] for r in rows}),
        unknown_author_journalism=news_unknown,duplicate_flags=duplicate_flags,original_freeze_intact=True,
        original_freeze_files=original,anchors_sha256=sha((PRIVATE/'anchors.jsonl').read_bytes()),
        checks='Every source/anchor hash and source slice, upstream BNC member/CSV reconstruction, date evidence, genre counts, author/work caps, split components, no source overlap, exact and 80% eight-word-shingle containment vs old and new',
        review_scope='All natural-unit boundaries/attribution reviewed; bounded prose content spot-check. Not exhaustive manual reading or independent verification of every historical bibliographic assertion.',
        date_precision='Explicit print edition years or conservative prewar composition upper bounds; never ebook/web release dates',
        training_use=False)
    save(PRIVATE/'validation.json',summary)
    if (PUBLIC/'freeze.json').exists():
        frozen=json.loads((PUBLIC/'freeze.json').read_text())
        assert frozen['private_anchors_sha256']==summary['anchors_sha256']
        assert frozen['index_sha256']==sha((PUBLIC/'human-index.jsonl').read_bytes())
        assert frozen['validation_sha256']==sha((PUBLIC/'validation.json').read_bytes())
    else:save(PUBLIC/'validation.json',summary)
    return summary


def freeze():
    if (PUBLIC/'freeze.json').exists():raise FileExistsError('Preserve existing freeze')
    report=validate();rows=generation.read_lines(PRIVATE/'anchors.jsonl')
    index=[]
    for row in rows:
        source=json.loads((intake.ROOT/'sources'/sha(row['document_id'].encode())[:24]/'receipt.json').read_text(encoding='utf-8'))
        index.append({k:v for k,v in row.items() if k not in ('text','before','after')}|dict(title=source['decision']['title'],
            provenance_transformation=source['transformation'],upstream_locator=source.get('upstream_locator'),
            date_precision=source['decision']['date_evidence']))
    save_lines(PUBLIC/'human-index.jsonl',index)
    manifest=dict(collection_id=PUBLIC.name,status='frozen',units=600,frozen_at=now(),
        private_anchors_sha256=report['anchors_sha256'],index_sha256=sha((PUBLIC/'human-index.jsonl').read_bytes()),
        validation_sha256=sha((PUBLIC/'validation.json').read_bytes()),
        original_freeze_intact=True,human_text_publication=False,used_for_training=False)
    save(PUBLIC/'freeze.json',manifest)
    return manifest


def amend_boundary():
    """Preserve the initial receipt and fix one proven cross-letter boundary."""
    old_private=LOCAL_DATA/'mixed-text-v1/humans-600-v1'
    rows=generation.read_lines(old_private/'anchors.jsonl')
    specs=generation.read_lines(expansion.ROOT/'reviewed-anchor-specs.jsonl')
    bad=next(r for r in rows if r['unit_id']=='new-human-4b400a6481cb6a90d47f')
    signature=re.search(r'(?im)^A\. GRAY\.[ \t]*\r?$',bad['text'])
    if not signature:raise ValueError('Expected source signature absent')
    assert 'TO HIS FATHER.' in bad['text'][signature.end():]
    end=signature.end()
    while bad['text'][end-1].isspace():end-=1
    original_id=bad['unit_id'];bad['unit_id']+='-a1';bad['text']=bad['text'][:end]
    bad['text_sha256']=sha(bad['text'].encode());bad['offsets']['anchor'][1]=bad['offsets']['anchor'][0]+end
    bad['offsets']['after']=[bad['offsets']['anchor'][1]]*2
    spec=next(r for r in specs if r['unit_id']==original_id)
    spec.update(unit_id=bad['unit_id'],anchor_end=bad['offsets']['anchor'][1],after_end=bad['offsets']['anchor'][1])
    PRIVATE.mkdir(exist_ok=False)
    save_lines(PRIVATE/'anchors.jsonl',rows);save_lines(PRIVATE/'anchor-specs.jsonl',specs)
    amendment=dict(previous_version='mixed-human-600-v1',replacement_version='mixed-human-600-v1.1',
        reason='Final full-text boundary check found an Asa Gray letter followed by a second letter; stop at the first A. GRAY. signature.',
        original_unit_id=original_id,corrected_unit_id=bad['unit_id'],preserved_old_freeze=True,
        original_human_1000_unchanged=True,model_use_before_correction=False)
    save(REPO_ROOT/'data/collections/mixed-human-600-v1/withdrawal.json',amendment)
    save(PUBLIC/'amendment.json',amendment)
    return amendment


def pilot():
    rows=generation.read_lines(PRIVATE/'anchors.jsonl');selected=[];decisions=[]
    for genre in expansion.GENRES:
        candidates=sorted([r for r in rows if r['genre']==genre and r['split']=='development'],key=lambda r:sha(r['unit_id'].encode()))
        preferred={
            'fiction':['new-human-76a416cea2d003a193a9','new-human-25e2532065438c585e30'],
            'poetry':['new-human-25011ed5757ed42b6470','new-human-78875e4d98412ae0f959']}
        if genre in preferred:candidates=sorted(candidates,key=lambda r:preferred[genre].index(r['unit_id']) if r['unit_id'] in preferred[genre] else 999)
        chosen_groups=set()
        for parent in candidates:
            if parent['group'] in chosen_groups:continue
            row=dict(parent);text=parent['text']
            if genre in ('poetry','correspondence'):
                # Interior lines/paragraphs of the retained whole natural unit, no title/byline.
                if genre=='poetry':
                    lines=list(re.finditer(r'[^\r\n]+',text));lines=[m for m in lines if m.group().strip()]
                    if len(lines)<10:continue
                    b=lines[max(2,len(lines)//3)].start();c=lines[min(len(lines)-3,2*len(lines)//3)].end()
                    visible_start=lines[1].start();visible_end=len(text)
                else:
                    blanks=list(re.finditer(r'(?:\r*\n[ \t]*){2,}',text))
                    if len(blanks)<2:continue
                    visible_start=blanks[0].end();visible_end=blanks[-1].start()
                    tokens=list(re.finditer(r'\S+',text[visible_start:visible_end]))
                    ends=[i+1 for i,t in enumerate(tokens) if expansion.sentence_end(t.group())]
                    choices=[e for e in ends if 0<e<len(tokens)]
                    if len(choices)<2:continue
                    left=min(choices,key=lambda e:abs(e-len(tokens)/3))
                    right=min([e for e in choices if e>left],key=lambda e:abs(e-2*len(tokens)/3),default=None)
                    if right is None:continue
                    b=visible_start+tokens[left].start();c=visible_start+tokens[right-1].end()
                row.update(text=text[b:c],before=text[visible_start:b],after=text[c:visible_end],text_sha256=sha(text[b:c].encode()),
                    eligible_conditions=['append','prepend','infill'],
                    offsets=dict(before=[parent['offsets']['anchor'][0]+visible_start,parent['offsets']['anchor'][0]+b],
                        anchor=[parent['offsets']['anchor'][0]+b,parent['offsets']['anchor'][0]+c],
                        after=[parent['offsets']['anchor'][0]+c,parent['offsets']['anchor'][0]+visible_end]))
            row['parent_unit_id']=parent['unit_id'];row['unit_id']=parent['unit_id']+'-pilot'
            row['parent_collection_id']=PUBLIC.name
            row['withheld_originals']={
                'append':dict(text=row['after'],sha256=sha(row['after'].encode()),offsets=row['offsets']['after']),
                'prepend':dict(text=row['before'],sha256=sha(row['before'].encode()),offsets=row['offsets']['before']),
                'infill':dict(text=row['text'],sha256=row['text_sha256'],offsets=row['offsets']['anchor'])}
            selected.append(row);chosen_groups.add(parent['group'])
            decisions.append(dict(unit_id=row['unit_id'],parent=parent['unit_id'],genre=genre,
                reviewer_status='pending displayed-passage recognizability review',title_byline_metadata_in_prompt=False))
            if len(chosen_groups)==2:break
        assert len(chosen_groups)==2,genre
    target=LOCAL_DATA/'mixed-text-v1/pilot-review-v1'
    if target.exists():
        archived=target.with_name('pilot-review-draft-'+sha((target/'anchors.jsonl').read_bytes())[:12])
        target.rename(archived)
    target.mkdir(exist_ok=False)
    save_lines(target/'anchors.jsonl',selected);save_lines(target/'anchor-review.jsonl',decisions)
    prompts=[];document=['# Twelve pilot anchors and exact conditional prompts','',
        'Private human text. Review only: no provider requests have been submitted. All parents are development units.',
        'The main pilot uses Sol and Opus. The same exact prompts go to both. Withheld originals are saved separately and excluded from each applicable prompt.','']
    for number,row in enumerate(selected,1):
        document += [f'## {number}. {row["genre"]} — {row["unit_id"]}',
                     f'Authors: {", ".join(row["authors"]) or "Unidentified in source"}. Source: {row["document_id"]}. Parent: {row["parent_unit_id"]}.',
                     '', '### Human anchor', '', '```text',row['text'],'```','']
        for condition in generation.CONDITIONS:
            exact=generation.prompt(row,condition)
            prompts.append(dict(unit_id=row['unit_id'],condition=condition,prompt=exact,prompt_sha256=sha(exact.encode())))
            document += ['### '+condition,'','```text',exact,'```','']
    save_lines(target/'exact-prompts.jsonl',prompts)
    (target/'PILOT-ANCHORS-AND-PROMPTS.md').write_bytes('\n'.join(document).encode())
    return dict(anchors=12,distinct_prompts=len(prompts),proposed_requests=len(prompts)*2,private_review=str(target/'PILOT-ANCHORS-AND-PROMPTS.md'))


def main():
    global PRIVATE,PUBLIC
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['validate','freeze','pilot','amend-boundary'])
    parser.add_argument('--version',choices=['v1','v1.1'],default='v1.1')
    args=parser.parse_args()
    PRIVATE=LOCAL_DATA/('mixed-text-v1/humans-600-'+args.version)
    PUBLIC=REPO_ROOT/('data/collections/mixed-human-600-'+args.version)
    result={'validate':validate,'freeze':freeze,'pilot':pilot,'amend-boundary':amend_boundary}[args.action]()
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
