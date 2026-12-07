"""Token-to-word evidence and source-coordinate aggregation, without model imports."""
from bisect import bisect_left,bisect_right
import math
import re

from .scanner import coordinates


def token_words(text,offsets,probabilities):
    if len(offsets)!=len(probabilities):raise ValueError('Token scores and offsets differ')
    words=list(re.finditer(r'\S+',text));starts=[w.start() for w in words];ends=[w.end() for w in words];sums=[0.]*len(words);counts=[0]*len(words)
    for (a,b),score in zip(offsets,probabilities):
        if not 0<=a<=b<=len(text):raise ValueError('Tokenizer coordinates exceed canonical text')
        if a==b:continue
        if not math.isfinite(score) or not 0<=score<=1:raise ValueError('Invalid token evidence')
        for i in range(bisect_right(ends,a),bisect_left(starts,b)):
            sums[i]+=score;counts[i]+=1
    if any(c==0 for c in counts):raise ValueError('Uncovered canonical word')
    return [s/c for s,c in zip(sums,counts)]


def aggregate_words(doc,planned,predictions,threshold=.5,include_word_scores=False):
    if len(planned)!=len(predictions):raise ValueError('Window word-score count differs')
    if not math.isfinite(threshold) or not 0<=threshold<=math.nextafter(1.,math.inf):raise ValueError('Invalid model operating point')
    sums=[0.]*len(doc['words']);counts=[0]*len(sums);rendered_windows=[]
    for window,scores in zip(planned,predictions):
        if len(scores)!=window['word_end']-window['word_start']:raise ValueError('Word scores do not match planned window')
        if any(not math.isfinite(s) or not 0<=s<=1 for s in scores):raise ValueError('Invalid word evidence')
        for i,score in enumerate(scores,window['word_start']):sums[i]+=score;counts[i]+=1
        rendered_windows.append({k:v for k,v in window.items() if k!='text'}|dict(score=max(scores),flagged=max(scores)>=threshold,mean_word_score=sum(scores)/len(scores),maximum_word_score=max(scores)))
    evidence=[s/c if c else None for s,c in zip(sums,counts)];highlights=[];active=None
    for i,(word,score) in enumerate(zip(doc['words'],evidence)):
        if score is None or score<threshold:active=None;continue
        if active is not None and active['last_word']==i-1 and not doc['text'][active['end']:word['start']].strip():
            active.update(end=word['end'],last_word=i);active['scores'].append(score)
        else:
            active=dict(start=word['start'],end=word['end'],last_word=i,scores=[score]);highlights.append(active)
    output=[coordinates(doc,h['start'],h['end'])|dict(score=sum(h['scores'])/len(h['scores']),minimum_score=min(h['scores']),maximum_score=max(h['scores'])) for h in highlights]
    covered=sum(c>0 for c in counts);maximum=max((s for s in evidence if s is not None),default=None);flagged=sum(s is not None and s>=threshold for s in evidence)
    result=dict(status='scored' if covered else 'unsupported_length',document_score=maximum,probability_ai=None,flagged=maximum>=threshold if maximum is not None else None,threshold=threshold,canonical_words=len(counts),scored_words=covered,highlighted_words=flagged,scored_text_fraction=covered/len(counts) if counts else 0,highlighted_text_fraction=flagged/covered if covered else 0,highlights=output,windows=rendered_windows,evidence_type='mean subword token evidence per word, averaged across covering windows',score_meaning='Uncalibrated provenance evidence; highlights are not causal linguistic explanations')
    if include_word_scores:result['word_scores']=[coordinates(doc,w['start'],w['end'])|dict(score=s) for w,s in zip(doc['words'],evidence)]
    return result
