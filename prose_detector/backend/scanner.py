"""Layout-neutral inputs with explicit original-text and UTF-16 coordinates."""
from difflib import SequenceMatcher
import hashlib
import re
import unicodedata

from prose_detector.models.encoder_input import canonical_text,INPUT_POLICY


def digest(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()


def normalization_map(text,normalized):
    if normalized==text:return [(i,i+1) for i in range(len(text))]
    # Normalize starter/mark clusters rather than quadratically diffing long prose.
    clusters=[];start=0
    def jamo(c):return '\u1100'<=c<='\u11ff' or '\ua960'<=c<='\ua97f' or '\ud7b0'<=c<='\ud7ff'
    for i,char in enumerate(text):
        if i and not unicodedata.category(char).startswith('M'):
            hangul=jamo(char) and (jamo(text[i-1]) or '\uac00'<=text[i-1]<='\ud7a3')
            if not hangul:clusters.append((start,i));start=i
    if text:clusters.append((start,len(text)))
    pieces=[];mapping=[]
    for a,b in clusters:
        raw=text[a:b];piece=unicodedata.normalize('NFKC',raw);pieces.append(piece)
        mapping.extend([(a+i,a+i+1) for i in range(len(piece))] if piece==raw else [(a,b)]*len(piece))
    if ''.join(pieces)==normalized:return mapping
    # Rare cross-cluster compositions keep a conservative exact alignment.
    if len(text)>10000:raise ValueError('Unsupported Unicode composition in a long document; offsets were not approximated')
    mapping=[None]*len(normalized)
    for tag,a,b,c,d in SequenceMatcher(None,text,normalized,autojunk=False).get_opcodes():
        for i in range(c,d):mapping[i]=(a+i-c,a+i-c+1) if tag=='equal' else (a,b)
    return mapping


def document(text):
    if not isinstance(text,str):raise ValueError('text must be a string')
    normalized=unicodedata.normalize('NFKC',text)
    mapping=normalization_map(text,normalized)
    words=[];parts=[];position=0
    for match in re.finditer(r'\S+',normalized):
        token=match.group()
        if len(token)<=6 and not token.strip('#'):continue
        if parts:position+=1
        coordinates=mapping[match.start():match.end()]
        words.append(dict(start=min(x[0] for x in coordinates),end=max(x[1] for x in coordinates),
                          canonical_start=position,canonical_end=position+len(token)))
        parts.append(token);position+=len(token)
    canonical=' '.join(parts)
    if canonical!=canonical_text(text):raise ValueError('Offset mapper differs from retained input policy')
    utf16=[0]
    for char in text:utf16.append(utf16[-1]+(2 if ord(char)>0xffff else 1))
    return dict(text=text,canonical=canonical,words=words,utf16=utf16,text_sha256=digest(text),input_policy=INPUT_POLICY)


def coordinates(doc,start,end):
    return dict(start=start,end=end,start_utf16=doc['utf16'][start],end_utf16=doc['utf16'][end])


def windows(doc,nominal=200,stride_fraction=.5,short_policy='unsupported',form='prose'):
    if nominal not in (200,500):raise ValueError('window_words must be 200 or 500')
    if not .1<=stride_fraction<=1:raise ValueError('stride_fraction must be between 0.1 and 1')
    if short_policy not in ('unsupported','whole'):raise ValueError('Unknown short_text_policy')
    if form not in ('prose','verse'):raise ValueError('form must be prose or verse')
    ws=doc['words'];n=len(ws);minimum=int(nominal*.9);maximum=int(nominal*1.1)
    if not n:return []
    boundaries={0,n}
    for i,word in enumerate(ws):
        token=doc['canonical'][word['canonical_start']:word['canonical_end']]
        if form=='prose' and re.search(r'[.!?][\"\u201d\u2019\x27)\]]*$',token):boundaries.add(i+1)
        if form=='verse' and i+1<n and '\n' in doc['text'][word['end']:ws[i+1]['start']]:boundaries.add(i+1)
    pairs=[]
    if n<minimum:
        if short_policy=='whole':pairs=[(0,n,'whole_short')]
    else:
        start=0;stride=max(1,int(nominal*stride_fraction))
        while n-start>=minimum:
            choices=[b for b in boundaries if start+minimum<=b<=min(n,start+maximum)]
            end=min(choices,key=lambda b:(abs(b-start-nominal),b)) if choices else min(n,start+nominal)
            pairs.append((start,end,'sentence_or_line' if choices else 'word_fallback'))
            if end==n:break
            desired=start+stride
            starts=[b for b in boundaries if start<b<=end and abs(b-desired)<=int(nominal*.1)]
            start=min(starts,key=lambda b:(abs(b-desired),b)) if starts else desired
        if pairs and pairs[-1][1]<n:
            starts=[b for b in boundaries if max(0,n-maximum)<=b<=n-minimum]
            start=min(starts,key=lambda b:(abs(n-b-nominal),b)) if starts else max(0,n-nominal)
            pairs.append((start,n,'tail'))
    result=[];seen=set()
    for a,b,kind in pairs:
        if (a,b) in seen:continue
        seen.add((a,b))
        first,last=ws[a],ws[b-1]
        text=doc['canonical'][first['canonical_start']:last['canonical_end']]
        result.append(dict(window_id=digest(text),text=text,word_start=a,word_end=b,actual_words=b-a,
                           kind=kind,**coordinates(doc,first['start'],last['end'])))
    return result


def aggregate(doc,planned,scores,threshold=.5,include_word_scores=False):
    if len(planned)!=len(scores):raise ValueError('Model returned wrong number of window scores')
    sums=[0.]*len(doc['words']);counts=[0]*len(sums);result_windows=[]
    for window,score in zip(planned,scores):
        if not isinstance(score,(int,float)) or not 0<=score<=1:raise ValueError('Invalid detector score')
        result_windows.append({k:v for k,v in window.items() if k!='text'}|dict(score=float(score),flagged=score>=threshold))
        for i in range(window['word_start'],window['word_end']):sums[i]+=score;counts[i]+=1
    evidence=[s/c if c else None for s,c in zip(sums,counts)]
    highlights=[];active=None
    for i,(word,score) in enumerate(zip(doc['words'],evidence)):
        if score is not None and score>=threshold:
            if active is not None and active['last_word']==i-1 and not doc['text'][active['end']:word['start']].strip():
                active.update(end=word['end'],last_word=i);active['scores'].append(score)
            else:
                active=dict(start=word['start'],end=word['end'],last_word=i,scores=[score]);highlights.append(active)
        else:active=None
    rendered=[coordinates(doc,h['start'],h['end'])|dict(score=sum(h['scores'])/len(h['scores']),
               minimum_score=min(h['scores']),maximum_score=max(h['scores'])) for h in highlights]
    covered=sum(c>0 for c in counts);flagged=sum(s is not None and s>=threshold for s in evidence)
    overall=max((s for s in evidence if s is not None),default=None)
    result=dict(status='scored' if covered else 'unsupported_length',document_score=overall,
        probability_ai=None,flagged=overall>=threshold if overall is not None else None,
        threshold=threshold,canonical_words=len(counts),scored_words=covered,highlighted_words=flagged,
        scored_text_fraction=covered/len(counts) if counts else 0,
        highlighted_text_fraction=flagged/covered if covered else 0,
        highlights=rendered,windows=result_windows,
        score_meaning='Uncalibrated detector evidence; highlighted coverage is not an AI-authored fraction')
    if include_word_scores:result['word_scores']=[coordinates(doc,w['start'],w['end'])|dict(score=s) for w,s in zip(doc['words'],evidence)]
    return result
