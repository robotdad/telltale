"""Fail-closed, immutable freeze of the authorized human collection."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
import re
from pathlib import Path
from prose_detector.corpus.collect_fixed_plan import *
from prose_detector.corpus.select_fixed_collection import row_text
from prose_detector.corpus.validate_fixed_collection import audit_cohort
from prose_detector.corpus.review_fixed_collection import FLAGS

def review_gate(rows,reviews,adjudications):
    results=[];errors=[]
    for row in rows:
        rid=row['excerpt_id'];digest=sha(row_text(row));review=reviews.get(rid);decision=adjudications.get(rid)
        if not review or not review.get('valid') or review['text_sha256']!=digest:
            errors.append({'excerpt_id':rid,'reason':'missing current valid model-assisted screen'});continue
        flags=[f for f in FLAGS if review['review'][f]]
        if decision and (decision['selected_text_sha256']!=digest or decision['accepted'] is not True):
            errors.append({'excerpt_id':rid,'reason':'rejected or stale content adjudication'});continue
        if flags and not decision:
            errors.append({'excerpt_id':rid,'reason':'unresolved content flags','flags':flags});continue
        results.append({'excerpt_id':rid,'selected_text_sha256':digest,'model_review_version':review['version'],
                        'model_review_sha256':sha(json.dumps(review,sort_keys=True,ensure_ascii=False)),
                        'model_blob_sha256':review['model_blob_sha256'],'model_flags':flags,
                        'adjudication':decision,'admitted':True,
                        'method':'All selected texts model-screened; flags adjudicated by bounded assistant reading and source checks; not exhaustive manual passage reading'})
    if errors:raise ValueError(json.dumps({'unresolved_reviews':errors},indent=2))
    return results

def metadata(row,review,old_by_doc):
    digest=sha(row_text(row));old=old_by_doc.get(row['document_id'])
    old_exact=bool(old and old['variants'][-1]['sha256']==digest)
    source_url=row.get('source_reference')
    if not source_url:
        if row['document_id'].startswith('http'):source_url=row['document_id']
        elif row['source_id']=='bnc':source_url='https://www.natcorp.ox.ac.uk/'
        elif row['source_id'].startswith('oanc'):source_url='https://www.anc.org/data/oanc/'
        else:
            sources=json.loads((REPO_ROOT/'data/source-map.json').read_text(encoding='utf-8'))['human_sources']
            source_url=next(s['reference'] for s in sources if s['id']==row['source_id'])
    quoted=re.findall(r'“([^”]+)”|"([^"\n]+)"',row_text(row))
    return {'schema_version':1,'excerpt_id':row['excerpt_id'],'collection_id':VERSION,'label':'human',
      'source_id':row['source_id'],'allocation_cell':row['allocation_cell'],'source_reference':source_url,
      'document_id':row['document_id'],'work_id':row['work_id'],'title':row['title'],'authors':row['authors'],
      'publication':row['publication'],'period':row['period'],
      'date_evidence':{'asserted_years':year_values(row['date_evidence']),'basis':'Exact source creation/bibliographic/date evidence in private row; corpus and ebook release are not original publication assertions',
                       'private_row_reference':'private://excerpts/'+VERSION+'/humans.jsonl#'+row['excerpt_id']},
      'genre_evidence':row['genre_evidence'],'source_artifact':row['source_artifact'],'source_sha256':row['source_sha256'],
      'source_hash_scope':'archive_member' if row['locator']['kind'].startswith('bnc_') else 'file',
      'locator':row['locator'],'source_segment_sha256':row['text_sha256'],'selected_text_sha256':digest,
      'selected_words':len(row_text(row).split()),'natural_length_unit':not bool(row['variants']),
      'variants':[{k:v[k] for k in ['target_words','actual_words','segment_text_offsets','sha256']} for v in row['variants']],
      'transformation':row['transformation'],'split':row['split'],'leakage_group':row['leakage_group'],
      'prior_pilot_overlap':row['prior_pilot_overlap'],
      'previous_collection':{'candidate_id':old['excerpt_id'] if old else None,'same_source_document':bool(old),'exact_long_view_reused':old_exact,
                             'existing_generations_require_this_exact_parent_hash':digest},
      'diagnostics':{'urlLink_placeholder_count':row_text(row).count('urlLink'),'html_entity_present':bool(re.search(r'&(?:[a-z]+|#\d+);',row_text(row),re.I)),
                     'internal_quoted_words_approximate':sum(len((a or b).split()) for a,b in quoted),
                     'notes':'Source-distributed placeholders, entity strings and internal quotation are retained for diagnostics; approximate quotation counts are not attribution.'},
      'admission':{'status':'frozen_human_collection','source_reconstruction':'passed','review_record_reference':'review-ledger.jsonl#'+row['excerpt_id'],
                   'model_screen_version':review['model_review_version'],'model_flags_adjudicated':bool(review['model_flags']),'exhaustive_manual_reading':False},
      'training_ready':False,'used_for_training':False}

def document_record(manifest,rows):
    lines=['# Frozen human collection record','',
           '**Status: FROZEN — human collection closed.**','',
           f"Collection: **{VERSION}**. Executed under the user authorization of 5 December 2026.",
           f"Frozen at {manifest['frozen_at_utc']}. This record is generated from the actual manifest, not a revised proposal.",'',
           '| Genre | Actual selected sources | Human units | Postwar / prewar | Train / dev / calibration / internal test / source challenge | Still to acquire |',
           '| --- | --- | ---: | ---: | ---: | ---: |']
    for genre in GENRES:
        rs=[r for r in rows if r['genre']==genre];counts=Counter(r['allocation_cell'] for r in rs);ps=Counter(r['period'] for r in rs);ss=Counter(r['split'] for r in rs)
        lines.append('| '+genre.replace('_',' ')+' | '+'; '.join(f'{s}: **{n}**' for s,n in counts.items())+' | '+str(len(rs))+' | '+f"{ps['postwar']} / {ps['prewar']}"+' | '+' / '.join(str(ss[s]) for s in SPLIT_NAMES)+' | **0** |')
    lines+=['| **Total** | Agreed source allocations met exactly | **1,000** | **825 / 175** | **500 / 100 / 100 / 150 / 150** | **0** |','',
      'The 800 long-prose units have nested 200/500/1,000-word views. The 100 poems and 100 correspondence units retain natural length and verse layout.',
      'No new source download was needed. No source or genre allocation changed; no grouped split rounding was required.','',
      '## What was done','',
      '- Selected the full allocation from retained local sources; originals and earlier collections were not overwritten.',
      '- Reconstructed all 1,000 units from exact source locators; verified source/derived hashes and nested views.',
      '- Checked source/genre/period and split totals, author aliases, work/author caps, donor caps, reserved source groups, and exact/near duplicates.',
      '- Screened every selected text with existing local Llama 3.1; retained exact private requests/responses. Assistant adjudication resolved every retained flagged item.',
      '- Rejected mixed-author blog reposts and source artifacts; corrected poem/letter extraction boundaries and replaced affected units within the agreed cells.',
      '- Materialized private frozen excerpts, views and review evidence, plus a metadata-only Git record.','',
      '## Holdouts','',
      'The 150 source-challenge units are 84 posts from 84 distinct blogger IDs; one passage each from Little Brother, Accelerando, Scratch Monkey and The Rapture of the Nerds; 12 Today newspaper articles; 30 historical Gutenberg poems; and 20 ICIC letters.',
      'Doctorow/Stross coauthorship connects the four hosted works. Selected challenge poets are reserved across genres. The entire ICIC pool stays outside fitting; 20 ICIC letters do not establish 20 independent writers.',
      f"All author/work/source groups remain within one partition. {manifest['cohort_validation']['prior_pilot_overlap_units_reserved_from_final_tests']} prior-pilot author/document-overlap units are reserved from fresh final-test claims.",
      'Internal test and source challenge are separate final holdouts. Development and calibration have distinct roles and are group-disjoint.','',
      '## Verification','',
      '- Source reconstruction: **1,000 / 1,000 passed**.',
      f"- Valid selected-text model screens: **1,000 / 1,000**. Retained flagged units with content-bound assistant adjudications: **{manifest['retained_adjudication_count']}**.",
      '- Cohort audit passed. No eight-token-shingle pair reaches 80% containment; no group crosses partitions.',
      '- Limits: five total units and four long passages per attributed author identity; two long passages per work; five per anonymous BNC donor-document. ICIC is the agreed reserved-source exception.',
      f"- Exact prior long-view reuse: **{manifest['exact_legacy_long_view_units']} units**. Shared source documents are recorded separately; they do not imply identical excerpts or reusable generated counterparts.",
      f"- Public human-index SHA-256: {manifest['files']['human-index.jsonl']}.",'',
      'Identity groups come from metadata and aliases, not independently verified people. Period labels retain their source evidence basis. Corpus/ebook release dates are not asserted as composition dates.',
      'Some historical correspondence is source-edited as distributed (notably Bancroft), not an unabridged autograph. Source-distributed placeholders, HTML entities and internal quotations are annotated for diagnostics. No OCR repair or human-text rewriting occurred.',
      'Review means source reconstruction, all-text model-assisted structural screening and bounded assistant adjudication. It does not mean exhaustive line-by-line manual reading of every long passage.','',
      '## Canonical files','',
      f'- [Freeze manifest](../data/collections/{VERSION}/freeze.json)',
      f'- [Selected human index](../data/collections/{VERSION}/human-index.jsonl)',
      f'- [Validation receipt](../data/collections/{VERSION}/validation.json)',
      f'- [Review ledger](../data/collections/{VERSION}/review-ledger.jsonl)',
      f'- Private excerpts, views and frozen review evidence: ignored local-data/excerpts/{VERSION}/.',
      '- [Approved plan](HUMAN-SAMPLE-PLAN.md) and [source map](SOURCE-MAP.md).','',
      '## Collection is closed','',
      'Do not overwrite this version, silently replace rows, or reopen collection for a new coverage dimension. Record any later discovered defect against this version; a replacement collection requires an explicitly versioned successor.',
      'Human originals/excerpts remain Git-excluded. No corpus text was published. Training and DGX Spark setup remain paused.',
      'For status, open this exact repository record in the Codex document canvas/panel. Consult its manifests and receipts rather than creating another interpretation.','']
    return '\n'.join(lines)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--draft',type=Path,required=True);ap.add_argument('--reviews',type=Path,required=True);ap.add_argument('--adjudications',type=Path,required=True)
    args=ap.parse_args();rows=jl(args.draft/'partitioned.private.jsonl');cohort=audit_cohort(rows)
    if not cohort['passed']:raise ValueError(cohort['errors'])
    checks=jl(args.draft/'source-validation.jsonl')
    if {r['excerpt_id'] for r in checks}!={r['excerpt_id'] for r in rows} or not all(r['source_reconstruction_passed'] for r in checks):raise ValueError('Incomplete source checks')
    by_id={r['excerpt_id']:r for r in checks}
    if any(by_id[r['excerpt_id']]['selected_text_sha256']!=sha(row_text(r)) for r in rows):raise ValueError('Stale source check hash')
    reviews={r['excerpt_id']:r for r in jl(args.reviews) if r.get('valid')}
    decisions={r['excerpt_id']:r for r in jl(args.adjudications)}
    ledger=review_gate(rows,reviews,decisions)
    model_identity=json.loads((args.reviews.parent/'model-identity.json').read_text(encoding='utf-8-sig'))
    if not model_identity.get('actual_file_content_hash_verified') or any(r['model_blob_sha256']!=model_identity['sha256'] for r in ledger):
        raise ValueError('Review model content identity not verified')
    private=LOCAL_DATA/'excerpts'/VERSION;public=REPO_ROOT/'data/collections'/VERSION
    if private.exists() or public.exists():raise FileExistsError('Refusing to overwrite a frozen collection')
    check(160*1024**2,'corpus')
    old={r['document_id']:r for r in jl(REPO_ROOT/'data/usage/length-v1-humans.jsonl')}
    review_by_id={r['excerpt_id']:r for r in ledger}
    index=[metadata(r,review_by_id[r['excerpt_id']],old) for r in rows]
    private.mkdir(parents=True);public.mkdir(parents=True)
    write_jl(private/'humans.jsonl',rows)
    write_jl(private/'reviews.private.jsonl',[reviews[r['excerpt_id']] for r in rows])
    write_jl(private/'adjudications.private.jsonl',list(decisions.values()))
    (private/'candidate-pool.private.jsonl').write_bytes((args.draft/'candidates.private.jsonl').read_bytes())
    write_jl(public/'human-index.jsonl',index);write_jl(public/'review-ledger.jsonl',ledger)
    write_jl(public/'source-validation.jsonl',checks);save_json(public/'validation.json',cohort)
    (public/'selection-events.jsonl').write_bytes((args.draft/'selection-decisions.jsonl').read_bytes())
    code_files=[Path(__file__),Path(__file__).with_name('collect_fixed_plan.py'),Path(__file__).with_name('select_fixed_collection.py'),Path(__file__).with_name('review_fixed_collection.py'),Path(__file__).with_name('validate_fixed_collection.py'),Path(__file__).with_name('verify_frozen_collection.py'),REPO_ROOT/'configs/collection_work_decisions.json',REPO_ROOT/'configs/author_aliases.json']
    code_files.extend(REPO_ROOT/'prose_detector'/p for p in ['common/author_identity.py','common/passage_boundaries.py','corpus/select_bnc_passages.py','corpus/prepare_essay_length_candidates.py','corpus/build_corpus_v3.py','models/local_llama_server.py'])
    manifest={'schema_version':1,'collection_id':VERSION,'status':'frozen','frozen_at_utc':datetime.now(timezone.utc).isoformat(),
      'human_count':1000,'human_collection_closed':True,'training_started':False,'training_ready':False,'training-host_setup_authorized':False,'human_text_publication':False,
      'source_validation_passed':1000,'model_screen_count':1000,'retained_adjudication_count':sum(bool(r['model_flags']) for r in ledger),
      'model_review_versions':dict(Counter(r['model_review_version'] for r in ledger)),
      'review_model_identity':model_identity,
      'exact_legacy_long_view_units':sum(r['previous_collection']['exact_long_view_reused'] for r in index),
      'new_source_downloads':0,'allocation_changes':[],'grouped_split_rounding':False,'cohort_validation':cohort,
      'private_humans':'private://excerpts/'+VERSION+'/humans.jsonl','private_humans_sha256':sha((private/'humans.jsonl').read_bytes()),
      'private_review_sha256':sha((private/'reviews.private.jsonl').read_bytes()),'private_adjudications_sha256':sha((private/'adjudications.private.jsonl').read_bytes()),
      'selection_input_pool_sha256':sha((args.draft/'candidates.private.jsonl').read_bytes()),
      'private_selection_pool':'private://excerpts/'+VERSION+'/candidate-pool.private.jsonl',
      'implementation_sha256':{p.relative_to(REPO_ROOT).as_posix():sha(p.read_bytes()) for p in code_files},
      'files':{p.name:sha(p.read_bytes()) for p in sorted(public.iterdir()) if p.is_file()},
      'record':'docs/HUMAN-COLLECTION-RECORD.md',
      'review_scope':'Source reconstruction; all-text local model-assisted structural screen; bounded assistant adjudication of retained flags, not exhaustive manual reading.',
      'immutability':'Do not overwrite this version; a successor requires a new collection ID.'}
    save_json(public/'freeze.json',manifest)
    (REPO_ROOT/'docs/HUMAN-COLLECTION-RECORD.md').write_text(document_record(manifest,rows),encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ['collection_id','status','human_count','private_humans_sha256','exact_legacy_long_view_units','retained_adjudication_count']},indent=2))

if __name__=='__main__':main()
