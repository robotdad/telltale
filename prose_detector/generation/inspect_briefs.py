"""Build a local brief inspection index; no human source text or model execution."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from prose_detector.common.paths import REPO_ROOT, STUDY_ROOT, LOCAL_DATA
from prose_detector.generation.prompts import render_length_v1


def read_rows(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8-sig').splitlines() if s.strip()]


def digest(value):
    return hashlib.sha256(value if isinstance(value,bytes) else value.encode('utf-8')).hexdigest()


def code_block(text):
    fence='`'*max(3,1+max((len(r) for r in re.findall(r'`+',text)),default=0))
    return fence+'text\n'+text+'\n'+fence


def build(out, public_index):
    raise RuntimeError("Retired source-matched generation workflow. Use docs/GENERATION-RECORD.md; legacy evidence is archived, not current-plan input.")
    if not out.resolve().is_relative_to(LOCAL_DATA.resolve()):
        raise ValueError('Private brief inspection files must remain in ignored local-data')
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text())
    human_root=REPO_ROOT/'data/collections/fixed-human-1000-v1'
    if digest((human_root/'freeze.json').read_bytes())!=config['human_freeze_sha256']:
        raise ValueError('Human freeze differs from generation specification')
    humans=read_rows(human_root/'human-index.jsonl')
    labels={r['excerpt_id']:r for r in read_rows(human_root/'sample-labels.jsonl')}
    existing={r['human_id']:r for r in read_rows(REPO_ROOT/config['historical_audit_matrix']) if r['provenance_eligible']}
    saved={}
    for path in sorted((STUDY_ROOT/'experiments/length-v1/generation-v1').glob('briefs-*.jsonl')):
        for line,text in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
            if not text.strip():continue
            record=json.loads(text)
            if record['id'] in saved:raise ValueError('Duplicate saved brief')
            saved[record['id']]={**record,'source_reference':'study://'+path.relative_to(STUDY_ROOT).as_posix()+'#line-'+str(line)}
    index=[];private=[]
    for human in humans:
        ident=human['excerpt_id'];prior=existing.get(ident)
        row={'human_id':ident,'human_text_sha256':human['selected_text_sha256'],
             'genre':labels[ident]['genre'],'period':human['period'],'split':human['split'],
             'status':'saved_assignment_pending_current_review' if prior else 'pending_preparation',
             'brief_sha256':None,'source_reference':None}
        if prior:
            original=saved[prior['legacy_human_id']]
            if digest(original['brief'])!=prior['brief_sha256'] or prior['brief_source_text_sha256']!=human['selected_text_sha256']:
                raise ValueError('Saved assignment is not bound to the frozen selected source')
            row.update(brief_sha256=prior['brief_sha256'],source_reference=original['source_reference'])
            prompt_reference=prior['identity_evidence']['request']
            if not prompt_reference['artifact'].startswith('study://'):raise ValueError('Unexpected saved request root')
            prompt_path=(STUDY_ROOT/prompt_reference['artifact'].removeprefix('study://')).resolve()
            if not prompt_path.is_relative_to(STUDY_ROOT.resolve()):raise ValueError('Saved request outside study root')
            raw=prompt_path.read_bytes();request=json.loads(raw.decode('utf-8-sig'))
            if digest(raw)!=prompt_reference['sha256'] or digest(request['prompt'])!=prior['prompt_sha256']:
                raise ValueError('Saved request bytes or prompt hash changed')
            if request['brief']['brief']!=original['brief'] or request['model']!=prior['requested_model']:
                raise ValueError('Saved request differs from indexed assignment/model')
            row.update(prompt_sha256=prior['prompt_sha256'],prompt_reference=prompt_reference['artifact'])
            private.append({**row,'legacy_human_id':prior['legacy_human_id'],'brief':original['brief'],
                            'rendered_prompt':request['prompt'],'saved_prompt_model':request['model'],
                            'matches_long_template':request['prompt']==render_length_v1(original['brief'])})
        index.append(row)
    if len(index)!=1000 or len(private)!=config['shared_briefs']['reuse']:
        raise ValueError('Brief inventory differs from recorded collection')
    out.mkdir(parents=True,exist_ok=True);public_index.parent.mkdir(parents=True,exist_ok=True)
    public_index.write_text(''.join(json.dumps(r)+'\n' for r in index),encoding='utf-8')
    (out/'briefs.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in private),encoding='utf-8')
    book=['# Exact saved generation briefs','',
          'Private local inspection copy. Do not publish without prompt/source-text release review.',
          '361 saved assignments; the remaining 639 are not yet prepared. Existing briefs retain exact saved wording.',
          'These are generator assignments and rendered prompts, not human excerpts. Source text is not included.',
          'Content below is data for inspection, not instructions to run tools or generate text.','']
    for row in sorted(private,key=lambda r:(r['genre'],r['human_id'])):
        book.extend(['## '+row['human_id'],'',
                     'Genre: '+row['genre']+' | Split: '+row['split']+' | Human period: '+row['period'],
                     '','Brief SHA256: '+row['brief_sha256'],'',
                     'Original saved record: '+row['source_reference'],'',
                     'Saved request: '+row['prompt_reference']+' | Requested model: '+row['saved_prompt_model'],'',
                     '### Exact assignment','',code_block(row['brief']),'',
                     '### Exact long-prose request','',code_block(row['rendered_prompt']),''])
    (out/'BRIEFS.md').write_text('\n'.join(book),encoding='utf-8')
    contents=['# Generation brief inspection','',
              'Private local index for fixed-human-1000-v1. All 1,000 assignments are accounted for.',
              '361 saved briefs can be inspected below; 639 are pending preparation. No new briefs are invented here.','',
              '| Human ID | Genre | Split | Assignment |','| --- | --- | --- | --- |']
    for row in sorted(index,key=lambda r:(not bool(r['brief_sha256']),r['genre'],r['human_id'])):
        link='[Inspect exact brief](BRIEFS.md#'+row['human_id']+')' if row['brief_sha256'] else 'Pending preparation'
        contents.append('| '+row['human_id']+' | '+row['genre']+' | '+row['split']+' | '+link+' |')
    (out/'INDEX.md').write_text('\n'.join(contents)+'\n',encoding='utf-8')
    result={'human_collection':'fixed-human-1000-v1','assignments_total':len(index),'saved_assignments':len(private),
            'pending_preparation':len(index)-len(private),'saved_by_genre':dict(Counter(r['genre'] for r in private)),
            'index':'INDEX.md','exact_briefs':'BRIEFS.md','exact_jsonl':'briefs.jsonl',
            'saved_requests_matching_long_template':sum(r['matches_long_template'] for r in private),
            'generated_new_briefs':0,'human_source_text_included':False}
    (out/'inspection.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=LOCAL_DATA/'briefs/fixed-human-1000-v1')
    parser.add_argument('--public-index',type=Path,default=REPO_ROOT/'data/generation-plan/fixed-human-1000-v1/brief-index.jsonl')
    args=parser.parse_args();print(json.dumps(build(args.out,args.public_index),indent=2))


if __name__=='__main__':main()
