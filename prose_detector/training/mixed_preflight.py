"""CPU-only materialization of mixed-study manifests; never fit a model."""
import argparse
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re
import time

from prose_detector.common.paths import REPO_ROOT,LOCAL_DATA
from prose_detector.common.author_identity import key,link_names
from prose_detector.corpus.build_corpus_v3 import Groups
from prose_detector.models.encoder_input import canonical_text
from prose_detector.backend.scanner import document,windows
from prose_detector.generation import mixed_collection as collection,mixed_text as mixed,api_batches as api


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def sha(value):return hashlib.sha256(value).hexdigest()
def save(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def jl(p,rows):p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')


def human_groups(old,new):
    """Use existing author aliases, work/document identities and frozen groups."""
    g=Groups();names={a for r in old+new for a in r['authors'] if not a.startswith('blogger-id:')}
    link_names(g,names)
    for p in ['author_aliases.json','mixed_human_author_aliases.json']:
        for bundle in read(REPO_ROOT/'configs'/p):
            for name in bundle['names'][1:]:g.union('author:'+key(bundle['names'][0]),'author:'+key(name))
    tokens={};rows={}
    for r in old+new:
        ident=r.get('excerpt_id',r.get('unit_id'));rows[ident]=r
        values=['frozen:'+r.get('leakage_group',r.get('group')),'document:'+r['document_id'],'work:'+r['work_id']]
        values += ['author:'+a if a.startswith('blogger-id:') else 'author:'+key(a) for a in r['authors']]
        tokens[ident]=values
        for t in values[1:]:g.union(values[0],t)
    members=defaultdict(list)
    for ident,values in tokens.items():members[g.find(values[0])].append(ident)
    result={};conflicts=[]
    for members_in_group in members.values():
        splits={rows[i]['split'] for i in members_in_group};group='combined:'+sha('\n'.join(sorted(members_in_group)).encode())[:24]
        for ident in members_in_group:result[ident]=group
        if len(splits)>1:
            conflicts.append(dict(group=group,splits=sorted(splits),units=sorted(members_in_group),training_units=[i for i in members_in_group if rows[i]['split']=='train']))
    return result,conflicts


def assemble(anchor,condition,text):
    parts=([('human',anchor['text']),('ai',text)] if condition=='append' else [('ai',text),('human',anchor['text'])] if condition=='prepend' else [('human',anchor['before']),('ai',text),('human',anchor['after'])])
    body='';spans=[]
    for origin,part in parts:
        if body:body+='\n\n'
        start=len(body);body+=part;spans.append(dict(origin=origin,start=start,end=len(body)))
    return body,spans


def first_view(text,genre):
    if genre in ('poetry','correspondence'):return text
    w=windows(document(text),200)
    return w[0]['text'] if w else None


def view_locator(text,genre):
    if genre in ('poetry','correspondence'):
        return dict(kind='whole_natural_return',start=0,end=len(text),start_utf16=0,end_utf16=len(text.encode('utf-16-le'))//2)
    planned=windows(document(text),200)
    return {k:planned[0][k] for k in ('start','end','start_utf16','end_utf16','word_start','word_end','actual_words')} if planned else None


def window_id(case_id,window):
    return case_id+':'+str(window['word_start'])+'-'+str(window['word_end'])


def assign_weights(rows,conditional):
    """Every root is retained; hierarchical loss mass, not replacement sampling."""
    def recurse(items,fields,mass):
        if not fields:
            for r in items:r['weight']=mass/len(items)*len(rows)
            return
        groups=defaultdict(list)
        for r in items:groups[str(r.get(fields[0]))].append(r)
        for children in groups.values():recurse(children,fields[1:],mass/len(groups))
    for label in (0,1):
        subset=[r for r in rows if r['label']==label]
        fields=(['cohort','genre','group','source_unit'] if label==0 else (['cohort'] if conditional else [])+['genre','generator','condition','group','source_unit'])
        recurse(subset,fields,.5)
    assert abs(sum(r['weight'] for r in rows)-len(rows))<1e-6


def materialize(name):
    from tokenizers import Tokenizer
    started=time.monotonic();public=REPO_ROOT/'data/experiments'/name;private=LOCAL_DATA/'experiments'/name
    if public.exists() or private.exists():raise FileExistsError('Preserve prior preflight; use a new --run ID')
    public.mkdir(parents=True);private.mkdir(parents=True)
    plan=read(REPO_ROOT/'configs/ettin-mixed-v3-plan.json');tokenizer_path=LOCAL_DATA/'tokenizers/ettin-7662476/tokenizer.json'
    tokenizer=Tokenizer.from_file(str(tokenizer_path));tokenizer.no_truncation();tokenizer.no_padding()
    if sha(tokenizer_path.read_bytes())!='9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1':raise ValueError('Pinned tokenizer differs')
    original_humans=lines(LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl')
    old_freeze=read(REPO_ROOT/'data/collections/fixed-human-1000-v1/freeze.json')
    if sha((LOCAL_DATA/'excerpts/fixed-human-1000-v1/humans.jsonl').read_bytes())!=old_freeze['private_humans_sha256']:raise ValueError('Human freeze changed')
    fresh_path=LOCAL_DATA/'mixed-text-v1/humans-600-v1.1/anchors.jsonl';fresh=lines(fresh_path)
    new_freeze=read(REPO_ROOT/'data/collections/mixed-human-600-v1.1/freeze.json')
    if sha(fresh_path.read_bytes())!=new_freeze['private_anchors_sha256']:raise ValueError('Fresh human freeze changed')
    if sha((REPO_ROOT/'data/collections/mixed-human-600-v1.1/human-index.jsonl').read_bytes())!=new_freeze['index_sha256']:raise ValueError('Fresh human public index changed')
    group_map,conflicts=human_groups(original_humans,fresh)
    blocked_humans={i for r in conflicts for i in r['training_units']}
    exclusions=[];passages=[];all_hashes=defaultdict(set)
    def remember(text,split):all_hashes[sha(canonical_text(text).encode())].add(split)
    def add(row,text):
        clean=canonical_text(text)
        if not clean:raise ValueError('Empty canonical passage')
        if clean!=canonical_text(clean) or clean!=canonical_text('\r\n\t'.join(text.split())):raise ValueError('Layout policy differs')
        row.update(text=clean,text_sha256=sha(clean.encode()),actual_words=len(clean.split()))
        all_hashes[row['text_sha256']].add(row['split']);passages.append(row)
    for r in original_humans:
        text=next((v['text'] for v in r['variants'] if v['target_words']==200),r['text'])
        if sha(r['text'].encode())!=r['text_sha256']:raise ValueError('Original human text mismatch')
        remember(r['text'],r['split'])
        for v in r['variants']:remember(v['text'],r['split'])
        add(dict(id=r['excerpt_id'],source_unit=r['excerpt_id'],cohort='original_human',label=0,genre=r['genre'],split=r['split'],group=group_map[r['excerpt_id']],generator=None,condition='human',excerpt_locator=dict(frozen_collection='fixed-human-1000-v1',unit_id=r['excerpt_id'],view='200' if r['variants'] else 'whole',selected_view_sha256=sha(text.encode()))),text)
    for r in fresh:
        mixed.checked_anchor(r)
        for field in ('text','before','after'):remember(r[field],r['split'])
        text=first_view(r['text'],r['genre'])
        add(dict(id=r['unit_id'],source_unit=r['unit_id'],cohort='fresh_human',label=0,genre=r['genre'],split=r['split'],group=group_map[r['unit_id']],generator=None,condition='human',excerpt_locator=view_locator(r['text'],r['genre'])),text)
    gen_dir=REPO_ROOT/'data/collections/generated-representative-v2';gen_index=gen_dir/'generated-index.jsonl';gen_freeze=read(gen_dir/'freeze.json')
    if sha(gen_index.read_bytes())!=gen_freeze['index_sha256']:raise ValueError('Generated freeze changed')
    gen_rows=lines(gen_index);groups={};by_folder=defaultdict(list);roles=read(REPO_ROOT/'configs/generator_roles.json')['models'];historical=[]
    for r in gen_rows:
        if groups.setdefault(r['topic_group'],r['split'])!=r['split']:raise ValueError('Original assignment split conflict')
        by_folder[r['private_receipt_dir']].append(r)
    verified_generated=0
    for folder,subset in by_folder.items():
        base=LOCAL_DATA/folder;job=read(base/'job.json');requests={r['custom_id']:r for r in lines(base/'requests.jsonl')};raw={r['custom_id']:r for r in lines(base/'results.raw.jsonl')}
        for r in subset:
            req=requests[r['custom_id']];body=req['exact_request_body'];out=api.extract_result(job['provider'],raw[r['custom_id']]);parent=out['text'];a,b=r['character_offsets'];text=parent[a:b]
            if sha(parent.encode())!=r['parent_sha256'] or sha(text.encode())!=r['sha256']:raise ValueError('Original generated body mismatch')
            remember(text,r['split'])
            if sha(json.dumps(body,sort_keys=True,ensure_ascii=False).encode())!=r['request_body_sha256'] or any(r[k]!=req[k] for k in ('requested_model','prompt_sha256','assignment_id','genre','split')):raise ValueError('Original generation provenance mismatch')
            for v in r['views']:
                x,y=v['segment_text_offsets']
                if sha(text[x:y].encode())!=v['sha256']:raise ValueError('Original generated view mismatch')
                remember(text[x:y],r['split'])
            verified_generated+=1
            view=next((v for v in r['views'] if v['target_words']==200),None)
            if view:
                a,b=view['segment_text_offsets'];text=text[a:b]
            active=roles.get(r['model_key'],{}).get('include_in_primary_training',True)
            if not active:
                if r['split']=='train':historical.append(r['unit_id'])
                continue
            add(dict(id=r['unit_id'],source_unit=r['unit_id'],cohort='original_ai',label=1,genre=r['genre'],split=r['split'],group=r['topic_group'],generator=r['requested_model'],condition=r['condition'],excerpt_locator=dict(frozen_collection='generated-representative-v2',unit_id=r['unit_id'],root_character_offsets=r['character_offsets'],view_segment_text_offsets=view['segment_text_offsets'] if view else None)),text)
    print('Verified original roots',verified_generated,flush=True)
    cases,attempts,anchors=collection.ledger();snapshot_path=collection.ROOT/'validation-completed-v1/snapshot.json';snapshot=read(snapshot_path);copy_map={}
    from prose_detector.review.validate_mixed import algorithms_match
    if not algorithms_match(snapshot['implementation']):raise ValueError('Copying algorithm changed')
    audit_tasks=0
    for task in snapshot['tasks']:
        base=collection.ROOT/'validation-completed-v1'/task['model_key']/task['run'];receipt=read(base/'receipt.json')
        if receipt['inputs']!=task['input_hashes'] or not algorithms_match(receipt['implementation']):raise ValueError('Cached copying receipt changed')
        for input_name,digest in task['input_hashes'].items():
            if sha((mixed.ROOT/input_name).read_bytes())!=digest:raise ValueError('Copying input no longer matches')
        source=base/'results.private.jsonl'
        if sha(source.read_bytes())!=receipt['results_sha256']:raise ValueError('Copying result changed')
        for r in lines(source):copy_map[task['run'],task['model_key'],r['custom_id']]=r
        audit_tasks+=1
    out_cache={};case_rows=[];copy_counts=Counter();source_cache={}
    for c in cases:
        selected=next((a for a in attempts[c['case_id']] if a['status']=='eligible'),None) or next((a for a in attempts[c['case_id']] if a.get('ai_words',0)>0),None)
        if not selected:continue
        a=anchors[c['anchor_id']];ident=c['case_id'];source=selected['run'],c['model_key'];parent=c['parent_unit_id']
        if a['document_id'] not in source_cache:
            base=mixed.ROOT/'acquisition/sources'/sha(a['document_id'].encode())[:24];raw=(base/'original').read_bytes();decoded=(base/'text.txt').read_bytes()
            if sha(raw)!=a['source_sha256'] or sha(decoded)!=a['decoded_text_sha256']:raise ValueError('Fresh source changed')
            source_cache[a['document_id']]=decoded.decode('utf-8')
        text_source=source_cache[a['document_id']]
        for field,offset in [('text','anchor'),('before','before'),('after','after')]:
            x,y=a['offsets'][offset]
            if text_source[x:y]!=a[field]:raise ValueError('Source coordinates failed')
        if source not in out_cache:
            base=mixed.ROOT/source[0]/source[1]
            out_cache[source]=({r['custom_id']:r for r in lines(base/'outputs.jsonl')},{r['custom_id']:r for r in lines(base/'requests.jsonl')})
        output=out_cache[source][0][selected['custom_id']];req=out_cache[source][1][selected['custom_id']]
        if sha(output['text'].encode())!=selected['output_sha256'] or output['requested_model']!=selected['requested_model'] or output['prompt_sha256']!=req['prompt_sha256']:raise ValueError('Conditional response identity failed')
        expected=mixed.prompt(a,c['condition']);body=req['exact_request_body'];actual=body['messages'][0]['content'] if body['model'].startswith('claude-') else body['input']
        if actual!=expected or sha(expected.encode())!=selected['prompt_sha256'] or body['model']!=selected['requested_model']:raise ValueError('Conditional prompt reconstruction failed')
        copying=copy_map.get((source[0],source[1],selected['custom_id']));reasons=[]
        if copying is None:reasons.append('missing_copying_check')
        else:
            if copying['output_sha256']!=selected['output_sha256'] or copying['model']!=selected['requested_model']:raise ValueError('Copying identity mismatch')
            if copying['withheld_flag']:reasons.append('unresolved_withheld_overlap')
            if copying['visible_flag']:reasons.append('unresolved_visible_overlap')
            if not copying['withheld_assessable']:reasons.append('copying_unassessable')
        if parent in blocked_humans:reasons.append('cross_partition_source_group')
        for reason in reasons:copy_counts[reason]+=c['split']=='train'
        meta=dict(id='conditional:'+ident,source_unit=parent,case_id=ident,cohort='conditional_ai',label=1,genre=c['genre'],split=c['split'],group=group_map[parent],generator=selected['requested_model'],condition=c['condition'],selected_run=source[0],selected_custom_id=selected['custom_id'],output_sha256=selected['output_sha256'],exclusion_reasons=reasons)
        text=first_view(output['text'],c['genre'])
        remember(output['text'],c['split'])
        if text:add(meta.copy()|dict(excerpt_locator=view_locator(output['text'],c['genre'])),text)
        mixed_text,spans=assemble(a,c['condition'],output['text'])
        if sha(mixed_text.encode())!=selected['assembled_sha256']:raise ValueError('Assembly differs from frozen attempt')
        case_rows.append(meta|dict(text=mixed_text,spans=spans,ai_text=output['text'],passage_eligible=text is not None))
        if reasons and c['split']=='train':exclusions.append({k:v for k,v in meta.items() if k!='text'})
    duplicate_hashes={h for h,s in all_hashes.items() if len(s)>1};duplicate_ids=[]
    for r in passages:
        if r['split']!='train':continue
        reasons=list(r.get('exclusion_reasons',[]))
        if r['source_unit'] in blocked_humans:reasons.append('cross_partition_source_group')
        if r['text_sha256'] in duplicate_hashes:reasons.append('canonical_duplicate_across_partitions');duplicate_ids.append(r['id'])
        r['exclusion_reasons']=sorted(set(reasons))
        if reasons and r['cohort']!='conditional_ai':exclusions.append({k:v for k,v in r.items() if k!='text'})
    train=[r for r in passages if r['split']=='train' and not r.get('exclusion_reasons')]
    a_rows=[r.copy() for r in train if r['cohort']!='conditional_ai'];b_rows=[r.copy() for r in train]
    assign_weights(a_rows,False);assign_weights(b_rows,True)
    for arm,rows in [('A',a_rows),('B',b_rows)]:
        jl(private/f'{arm}-passages.private.jsonl',rows)
        jl(public/f'{arm}-manifest.jsonl',[{k:v for k,v in r.items() if k!='text'} for r in rows])
    print('Passage manifests',len(a_rows),len(b_rows),flush=True)
    c_windows=[];excluded_split_ids={r['source_unit'] for r in passages if r['split']=='train' and r.get('exclusion_reasons') and any(x in r['exclusion_reasons'] for x in ('cross_partition_source_group','canonical_duplicate_across_partitions'))}
    admitted_cases=[]
    for row in case_rows:
        if row['split']=='train' and (row['exclusion_reasons'] or row['source_unit'] in excluded_split_ids):continue
        doc=document(row['text']);planned=windows(doc,200,form='verse' if row['genre']=='poetry' else 'prose',short_policy='whole' if row['genre'] in ('poetry','correspondence') else 'unsupported')
        if not planned:
            if row['split']=='train':exclusions.append({k:v for k,v in row.items() if k not in ('text','ai_text','spans')}|dict(exclusion_reasons=['unsupported_mixed_length']))
            continue
        ai=next(s for s in row['spans'] if s['origin']=='ai');boundaries=[s['end'] for s in row['spans'][:-1]]
        centers=[sum(w['end']<=b for w in doc['words']) for b in boundaries]
        inside=[w for w in planned if w['start']>=ai['start'] and w['end']<=ai['end']]
        chosen=[min(planned,key=lambda w:(abs((w['word_start']+w['word_end'])/2-center),w['word_start'])) for center in centers]
        if inside:chosen.append(min(inside,key=lambda w:abs((w['start']+w['end'])/2-(ai['start']+ai['end'])/2)))
        if not chosen:chosen=planned[:1]
        seen=set()
        for w in chosen:
            if (w['word_start'],w['word_end']) in seen:continue
            seen.add((w['word_start'],w['word_end']));part_words=doc['words'][w['word_start']:w['word_end']];base=part_words[0]['canonical_start'];origins=[]
            for word in part_words:
                hit=[s for s in row['spans'] if s['start']<=word['start'] and word['end']<=s['end']]
                origins.append(1 if len(hit)==1 and hit[0]['origin']=='ai' else 0 if len(hit)==1 else -100)
            enc=tokenizer.encode(w['text']);labels=[]
            starts=[word['canonical_start']-base for word in part_words];ends=[word['canonical_end']-base for word in part_words]
            for x,y in enc.offsets:
                owners=set(origins[bisect_right(ends,x):bisect_left(starts,y)]) if x!=y else set()
                labels.append(next(iter(owners)) if len(owners)==1 else -100)
            if len(enc.ids)>7999:raise ValueError('Token window exceeds context')
            c_windows.append({k:v for k,v in row.items() if k not in ('text','ai_text','spans')}|dict(id=window_id(row['id'],w),text=w['text'],text_sha256=sha(w['text'].encode()),actual_words=w['actual_words'],window_offsets={k:w[k] for k in ('start','end','start_utf16','end_utf16','word_start','word_end')},token_ids=enc.ids,token_labels=labels,word_origin_counts=dict(Counter(origins)),tokens=len(enc.ids)))
    for row in c_windows:all_hashes[row['text_sha256']].add(row['split'])
    c_duplicate_hashes={h for h,s in all_hashes.items() if len(s)>1}
    held_windows={r['text_sha256'] for r in c_windows if r['split']!='train'}
    c_excluded=[];c_train=[]
    for row in c_windows:
        if row['split']!='train':continue
        if row['text_sha256'] in c_duplicate_hashes or row['text_sha256'] in held_windows:
            c_excluded.append(dict(id=row['id'],reason='canonical_mixed_window_duplicate_across_partitions'));continue
        row['pool']='mixed';c_train.append(row)
    c_windows=c_train;admitted_cases=sorted({r['case_id'] for r in c_windows})
    if any(r['text_sha256'] in held_windows for r in b_rows):raise ValueError('Passage overlaps a held-out localization window')
    jl(private/'C-mixed-windows.private.jsonl',c_windows)
    jl(public/'C-mixed-window-manifest.jsonl',[{k:v for k,v in r.items() if k not in ('text','token_ids','token_labels')} for r in c_windows])
    # Replay every B passage and add distinct all-human condition controls.
    pure=[];pure_keys={};control_proposals=0;control_aliases=0
    def add_pure(row,text):
        nonlocal control_aliases
        text=canonical_text(text);h=sha(text.encode());label=row['label']
        if h in held_windows or any(s!='train' for s in all_hashes.get(h,set())):
            c_excluded.append(dict(id=row['id'],reason='canonical_pure_window_duplicate_across_partitions'));return
        pair=(h,label)
        if pair in pure_keys:
            pure_keys[pair]['equivalent_input_ids'].append(row['id']);control_aliases+=row['cohort']=='fresh_human_control';return
        if (h,1-label) in pure_keys:raise ValueError('Identical pure text has conflicting origin labels')
        enc=tokenizer.encode(text);labels=[label if a!=b else -100 for a,b in enc.offsets]
        if len(enc.ids)>7999:raise ValueError('Pure localization input exceeds context')
        result=row|dict(pool='pure',text=text,text_sha256=h,actual_words=len(text.split()),token_ids=enc.ids,token_labels=labels,tokens=len(enc.ids),equivalent_input_ids=[])
        pure_keys[pair]=result;pure.append(result)
    for row in b_rows:add_pure({k:v for k,v in row.items() if k not in ('text','weight')},row['text'])
    for anchor in anchors.values():
        parent=anchor['parent_unit_id']
        if anchor['split']!='train' or parent in blocked_humans or parent in excluded_split_ids:continue
        for condition,held in anchor['withheld_originals'].items():
            text,_=assemble(anchor,condition,held['text']);text=first_view(text,anchor['genre'])
            if text is None:continue
            control_proposals+=1
            add_pure(dict(id='control:'+parent+':'+condition,source_unit=parent,label=0,cohort='fresh_human_control',genre=anchor['genre'],split='train',group=group_map[parent],generator=None,condition=condition),text)
    c_all=c_windows+pure;total_active=sum(sum(label!=-100 for label in r['token_labels']) for r in c_all)
    if len({r['id'] for r in c_all})!=len(c_all):raise ValueError('Localization window ID collision')
    def token_branch(items,fields,mass,origin):
        if not fields:
            for r in items:
                count=r['token_labels'].count(origin);r.setdefault('token_loss_weight_by_origin',{})[str(origin)]=mass/len(items)/count*total_active
            return
        children=defaultdict(list)
        for r in items:children[str(r.get(fields[0]))].append(r)
        for subset in children.values():token_branch(subset,fields[1:],mass/len(children),origin)
    for pool in ('mixed','pure'):
        for origin in (0,1):
            token_branch([r for r in c_all if r['pool']==pool and origin in r['token_labels']],['genre','generator','condition','group','source_unit'],.25,origin)
    totals={}
    for pool in ('mixed','pure'):
        for origin in (0,1):
            total=sum(r['token_labels'].count(origin)*r.get('token_loss_weight_by_origin',{}).get(str(origin),0) for r in c_all if r['pool']==pool)
            assert abs(total/total_active-.25)<1e-8;totals[f'{pool}:{origin}']=total
    jl(private/'C-training-windows.private.jsonl',c_all)
    jl(public/'C-training-window-manifest.jsonl',[{k:v for k,v in r.items() if k not in ('text','token_ids','token_labels')} for r in c_all])
    jl(public/'C-window-exclusions.jsonl',c_excluded)
    max_tokens=0
    for r in b_rows:
        n=len(tokenizer.encode(r['text']).ids);max_tokens=max(max_tokens,n)
        if n>7999:raise ValueError('Passage exceeds retained context')
    jl(public/'exclusions.jsonl',exclusions);jl(public/'split-conflicts.jsonl',conflicts)
    summary=dict(run=name,status='preflight_complete_no_training_started',training_started=False,model_inference_calls=0,original_generated_roots_verified=verified_generated,copying_tasks_verified=audit_tasks,source_documents_reconstructed=len(source_cache),human_source_group_conflicts=len(conflicts),training_humans_quarantined_by_split=len(blocked_humans),canonical_cross_partition_duplicate_ids=duplicate_ids,historical_original_training_units_excluded=len(historical),conditional_training_cases=5400,conditional_training_cases_with_copying_or_source_exclusions=len([r for r in case_rows if r['split']=='train' and r['exclusion_reasons']]),copying_reasons_nonexclusive=dict(copy_counts),admitted_localization_cases=len(admitted_cases),mixed_localization_windows=len(c_windows),max_passage_tokens=max_tokens,max_mixed_window_tokens=max((r['tokens'] for r in c_windows),default=0),elapsed_seconds=time.monotonic()-started,
        arms={arm:dict(total=len(rows),by_cohort=dict(Counter(r['cohort'] for r in rows)),by_genre=dict(Counter(r['genre'] for r in rows)),ai_by_model=dict(Counter(r['generator'] for r in rows if r['label']==1)),class_weight_totals={str(label):sum(r['weight'] for r in rows if r['label']==label) for label in (0,1)}) for arm,rows in [('A',a_rows),('B',b_rows)]},hashes={str(p.relative_to(REPO_ROOT)):sha(p.read_bytes()) for p in [REPO_ROOT/'configs/ettin-mixed-v3-plan.json',tokenizer_path,gen_index,snapshot_path,Path(__file__),private/'A-passages.private.jsonl',private/'B-passages.private.jsonl',private/'C-training-windows.private.jsonl']},remaining_work='Training implementation and execution authorization only; manifests/token labels/weights materialized; no fitting or inference performed')
    summary['arms']['C']=dict(total=len(c_all),mixed_windows=len(c_windows),pure_windows=len(pure),source_matched_control_proposals=control_proposals,duplicate_control_aliases=control_aliases,canonical_window_split_exclusions=len(c_excluded),by_pool_origin_token_weight=totals,nonignored_tokens=total_active)
    jl(public/'historical-exclusions.jsonl',[dict(id=i,reason='historical_generator_diagnostic_only') for i in historical]);save(public/'summary.json',summary)
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',default='ettin-mixed-v3-preflight-v3');args=p.parse_args()
    if Path(args.run).name!=args.run:raise ValueError('Run ID must be a directory name')
    print(json.dumps(materialize(args.run),indent=2))


if __name__=='__main__':main()
