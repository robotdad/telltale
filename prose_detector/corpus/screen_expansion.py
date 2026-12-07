"""Offline intake accounting and evidence extraction, not training approval."""
import hashlib
import json
import re
from collections import Counter
from prose_detector.corpus.acquire_expansion import OUT, save

def inspect(row,path):
    row['training_ready']=False
    if not path.exists():
        row['status']='not_acquired';return row
    raw=path.read_bytes();text=raw.decode('utf-8-sig')
    row.update(status='acquired_pending_review',raw_path=str(path),
               raw_sha256=hashlib.sha256(raw).hexdigest(),raw_bytes=len(raw),
               document_words=len(text.split()))
    receipt=path.with_name(path.name+'.receipt.json')
    if receipt.exists():
        r=json.loads(receipt.read_text(encoding='utf-8-sig'))
        if r['sha256']!=row['raw_sha256']:raise ValueError('Checksum mismatch '+str(path))
        row['receipt_path']=str(receipt)
    else:row['receipt_missing']=True
    row['screening_excerpts']={'opening':text[:2200],
      'middle':text[len(text)//2:len(text)//2+1000],'ending':text[-1000:]}
    row['evidence_lines']=[s[:350] for s in text.splitlines()
      if re.search(r'copyright|creative commons|originally|first published|this etext|license',s,re.I)][:25]
    row['format_flags']={'replacement_characters':text.count('\ufffd'),
      'soft_hyphens':text.count('\u00ad'),'has_formfeeds':'\f' in text,
      'document_too_short_for_1000_words':len(text.split())<1000}
    return row

def main():
    result=[]
    for row in json.loads((OUT/'discovery/pg-expanded-candidates.json').read_text(encoding='utf8')):
        row=dict(row);row['author']='; '.join(a.strip() for a in row['catalog']['Authors'].split(';') if '[' not in a)
        row=inspect(row,OUT/f'raw/pg-{row["id"]}.txt')
        if row['status'].startswith('acquired'):
            text=(OUT/f'raw/pg-{row["id"]}.txt').read_bytes().decode('utf-8-sig')
            note=re.search(r'(?:this etext was produced from|originally published in)[\s\S]{0,450}',text,re.I)
            row['original_publication_evidence']=note.group() if note else None
            years=re.findall(r'\b(?:18|19|20)\d{2}\b',note.group().split('Extensive research')[0] if note else '')
            row['source_note_years']=years
            row['date_screen']='postwar_source_note' if years and all(1945<=int(y)<=2021 for y in years) else 'pre1945_source_note' if years and min(map(int,years))<1945 else 'date_review_required'
        result.append(row)
    for row in json.loads((OUT/'ia-selection.json').read_text(encoding='utf8')):
        row=dict(row);ident=row['identifier'];row.update(source='internet_archive',id=ident)
        meta=OUT/f'metadata/ia-{ident}.json'
        if meta.exists():
            m=json.loads(meta.read_text(encoding='utf8')).get('metadata',{})
            row.update(metadata_path=str(meta),publisher=m.get('publisher'),
              catalog_creator=m.get('creator'),catalog_date=m.get('date'),
              rights_assertion=m.get('licenseurl'),rights_evidence_status='verify against source and publisher',
              transcription='unreviewed OCR',date_screen='catalog_date_only')
        row=inspect(row,OUT/f'raw/ia-{ident}.txt')
        row.update(source_policy='excluded_by_user',eligible_for_cohort=False,
                   exclusion_reason='No Internet Archive sources; no OCR cleanup workflow')
        result.append(row)
    for row in json.loads((OUT/'author-intake.json').read_text(encoding='utf8')):
        row=dict(row);row['date_screen']='author_page_2008';result.append(inspect(row,OUT/'raw/doctorow-little-brother.txt'))
    save(OUT/'screened-manifest.json',result)
    acquired=[r for r in result if r['status']=='acquired_pending_review']
    hashes=Counter(r['raw_sha256'] for r in acquired)
    summary={'candidate_works':len(result),'acquired':len(acquired),'not_acquired':len(result)-len(acquired),
      'acquired_by_source':dict(Counter(r['source'] for r in acquired)),
      'acquired_by_candidate_genre':dict(Counter(r['genre_candidate'] for r in acquired)),
      'date_screen':dict(Counter(r.get('date_screen','unknown') for r in acquired)),
      'raw_text_bytes':sum(r['raw_bytes'] for r in acquired),
      'duplicate_raw_hashes':{h:n for h,n in hashes.items() if n>1},
      'missing_receipts':[r['id'] for r in acquired if r.get('receipt_missing')],
      'training_ready':0,'note':'Whole documents/collections, not independent authors or approved passages.'}
    save(OUT/'screening-summary.json',summary);print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
