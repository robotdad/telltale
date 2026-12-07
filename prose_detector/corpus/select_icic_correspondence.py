"""OANC professional-letter holdout: clean source spans, never named-author claims."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from prose_detector.corpus.build_corpus_v3 import sha, norm
from prose_detector.common.storage import ROOT,check
from prose_detector.common.passage_boundaries import sentence_end

EXCLUDED_DOCUMENTS={
    '601CZL183':'Repeated full sentence and stray quotation mark in supplied source; retain for separate artifact stress set',
    '532C-L246':'Flattened list, outside continuous-prose cohort',
    '103C-L056':'Brochure Q&A headings, outside continuous-prose cohort',
}

def main():
    check(5*1024**2,'corpus')
    root=ROOT/'corpus/oanc'
    docs=[json.loads(l) for l in (root/'metadata-inventory.jsonl').read_text().splitlines()]
    docs=[d for d in docs if '/letters/icic/' in d['archive_member']]
    review_path=ROOT/'experiments/substantive-v3/passage-adjudications.jsonl'
    rejected_spans={};rejected_documents=set()
    if review_path.exists():
        for line in review_path.read_text(encoding='utf-8').splitlines():
            decision=json.loads(line)
            if decision['accepted'] is False and decision.get('scope')=='document':rejected_documents.add(decision['document_id'])
            if decision['accepted'] is False and decision.get('source_offsets_decoded_chars'):
                rejected_spans.setdefault(decision['document_id'],[]).append(decision['source_offsets_decoded_chars'])
    counts=Counter(); rejected=Counter(); selected=[]; seen=set(); selected_shingles=[]
    for doc in sorted(docs,key=lambda d:sha(d['document_id']+'correspondence-v3')):
        if len(selected)>=95:break
        if doc['document_id'] in rejected_documents:continue
        if Path(doc['archive_member']).stem in EXCLUDED_DOCUMENTS:
            rejected[EXCLUDED_DOCUMENTS[Path(doc['archive_member']).stem]]+=1;continue
        code=Path(doc['archive_member']).stem[:3]
        if counts[code]>=5:continue
        raw=Path(doc['raw_path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==doc['raw_sha256']
        text=raw.decode('utf-8-sig')
        words=list(re.finditer(r'\S+',text))
        candidates=[]
        for begin in range(35,max(35,len(words)-149)):
            if begin and not sentence_end(words[begin-1].group()):continue
            end=begin+180
            if end>=len(words):continue
            while end<len(words) and end-begin<250 and not sentence_end(words[end-1].group()):end+=1
            if not sentence_end(words[end-1].group()):continue
            if not 150<=end-begin<=250:continue
            startchar=words[begin].start();endchar=words[end-1].end()
            if any(max(startchar,a)<min(endchar,b) for a,b in rejected_spans.get(doc['document_id'],[])):continue
            span=text[startchar:endchar]
            if re.search(r'FIELD\s*\(|\bDear\b|\bSincerely\b|\bEnclos(?:ure|ed)\b|https?://|\bP\.?S\.?\s|\ufffd',span,re.I):
                rejected['template/header/signature/encoding cue']+=1;continue
            if re.search(r'\b\d{3}[-.)]\s*\d{3}[-.]\d{4}\b|[\w.+-]+@[\w.-]+',span):
                rejected['contact details']+=1;continue
            normalized=' '.join(span.split())
            digest=sha(norm(normalized))
            if digest in seen:continue
            tokens=re.findall(r'\w+',norm(normalized))
            shingles={' '.join(tokens[i:i+5]) for i in range(len(tokens)-4)}
            if any(len(shingles&old)/min(len(shingles),len(old))>=.8 for old in selected_shingles):
                rejected['near duplicate of selected letter']+=1;continue
            candidates.append((startchar,endchar,span,normalized,digest))
        if not candidates:continue
        start,end,raw_span,text,digest=min(candidates,key=lambda x:sha(doc['document_id']+str(x[0])))
        seen.add(digest);counts[code]+=1
        tokens=re.findall(r'\w+',norm(text))
        selected_shingles.append({' '.join(tokens[i:i+5]) for i in range(len(tokens)-4)})
        selected.append({'passage_id':'icic-'+sha(doc['document_id']+str(start))[:20],
            'document_id':doc['document_id'],'source':'OANC-ICIC','publication':'ICIC fundraising letters',
            'genre_provisional':'correspondence','subgenre':'professional philanthropic fundraising',
            'archive_member':doc['archive_member'],'source_path':doc['raw_path'],'source_sha256':doc['raw_sha256'],
            'source_offsets_decoded_chars':[start,end],'raw_text':raw_span,'text':text,'normalized_sha256':digest,
            'date_evidence':doc['publication_dates'],'authors':[],
            'sampling_group':'icic-filename-prefix:'+code,
            'leakage_groups':['source:OANC-ICIC'],
            'required_split':'source_holdout','independent_named_author_count':0,
            'authorship_note':'Individual writer unresolved; source-held-out as a whole. Filename-prefix cap is sampling diversity, not proven author identity.',
            'rights_evidence':'https://anc.org/data/oanc/download/',
            'transformation':'Interior sentence span and whitespace normalization only; no redaction placeholders in selected text',
            'audit_status':'pending correspondence/source review','label':None,'split':None})
    (root/'icic-review-candidates.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in selected),encoding='utf-8')
    receipt={'selected':len(selected),'filename_prefix_groups':len(counts),'max_per_prefix':max(counts.values(),default=0),
        'scope':'Professional fundraising letters, not personal correspondence',
        'individual_authors_verified':False,'entire_source_reserved_for_holdout':True,'rejected_windows':dict(rejected),
        'target':95,'training_ready':False}
    (root/'icic-selection-summary.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))

if __name__=='__main__':main()
