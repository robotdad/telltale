"""One analysis API for scripts and HTTP; model results remain independently visible."""
import json
import hashlib
import math
from pathlib import Path
import sqlite3
import threading
import time

from .registry import Registry
from .scanner import document,windows,aggregate,digest
from .document_policy import validate_policy,summarize_document

PROTOCOL='document-backend-v1'


class DetectorBackend:
    def __init__(self,registry,cache=None):
        self.registry=registry if isinstance(registry,Registry) else Registry(registry)
        self.lock=threading.RLock()
        self.loaded=None;self.adapter=None
        self.cache=sqlite3.connect(str(cache),check_same_thread=False) if cache else None
        if self.cache:
            self.cache.execute('CREATE TABLE IF NOT EXISTS scores (identity TEXT, text_hash TEXT, score REAL, PRIMARY KEY(identity,text_hash))')
            self.cache.execute('CREATE TABLE IF NOT EXISTS word_scores (identity TEXT, text_hash TEXT, scores TEXT, PRIMARY KEY(identity,text_hash))')

    def close(self):
        if self.adapter is not None:
            self.adapter.close();self.adapter=None;self.loaded=None
        if self.cache:self.cache.close();self.cache=None

    def predict(self,key,texts):
        identity=self.registry.identity(key);result=[None]*len(texts);missing={};cached=0
        for i,text in enumerate(texts):
            h=digest(text)
            row=self.cache.execute('SELECT score FROM scores WHERE identity=? AND text_hash=?',(identity,h)).fetchone() if self.cache else None
            if row:result[i]=row[0];cached+=1
            else:missing.setdefault(h,dict(text=text,indices=[]))['indices'].append(i)
        if missing:
            if self.loaded!=key:
                if self.adapter is not None:self.adapter.close()
                self.adapter=None;self.loaded=None
                self.adapter=self.registry.create(key);self.loaded=key
            items=list(missing.items())
            predictions=self.adapter.predict([r['text'] for _,r in items])
            if len(predictions)!=len(items):raise ValueError('Adapter score count differs')
            for (h,row),score in zip(items,predictions):
                score=float(score)
                if not 0<=score<=1:raise ValueError('Adapter returned invalid probability-shaped score')
                for i in row['indices']:result[i]=score
                if self.cache:self.cache.execute('INSERT OR REPLACE INTO scores VALUES (?,?,?)',(identity,h,score))
            if self.cache:self.cache.commit()
        return result,dict(cached_windows=cached,new_unique_windows=len(missing))

    def analyze(self,request):
        with self.lock:return self._analyze(request)

    def predict_words(self,key,texts):
        spec=self.registry.spec(key);identity=hashlib.sha256(json.dumps({k:v for k,v in spec.items() if k!='cutoff'},sort_keys=True).encode()).hexdigest();result=[None]*len(texts);missing={};cached=0
        for i,text in enumerate(texts):
            h=digest(text);row=self.cache.execute('SELECT scores FROM word_scores WHERE identity=? AND text_hash=?',(identity,h)).fetchone() if self.cache else None
            if row:result[i]=json.loads(row[0]);cached+=1
            else:missing.setdefault(h,dict(text=text,indices=[]))['indices'].append(i)
        if missing:
            if self.loaded!=key:
                if self.adapter is not None:self.adapter.close()
                self.adapter=None;self.loaded=None
                self.adapter=self.registry.create(key);self.loaded=key
            items=list(missing.items());predictions=self.adapter.predict_words([r['text'] for _,r in items])
            if len(predictions)!=len(items):raise ValueError('Token adapter output count differs')
            for (h,row),scores in zip(items,predictions):
                if len(scores)!=len(row['text'].split()) or any(not math.isfinite(s) or not 0<=s<=1 for s in scores):raise ValueError('Invalid token adapter word evidence')
                for i in row['indices']:result[i]=scores
                if self.cache:self.cache.execute('INSERT OR REPLACE INTO word_scores VALUES (?,?,?)',(identity,h,json.dumps(scores)))
            if self.cache:self.cache.commit()
        return result,dict(cached_windows=cached,new_unique_windows=len(missing))

    def _analyze(self,request):
        started=time.monotonic()
        if not isinstance(request,dict):raise ValueError('Analysis request must be a JSON object')
        if set(request)-{'text','model_ids','policy','window_words','stride_fraction','short_text_policy','form','include_word_scores','document_policy','evidence_cutoffs'}:
            raise ValueError('Unknown analysis request field')
        document_policy=validate_policy(request.get('document_policy'))
        text=request.get('text')
        if not isinstance(text,str):raise ValueError('text must be a string')
        if len(text)>2_000_000:raise ValueError('Document exceeds configured character limit')
        policy=request.get('policy',dict(mode='independent'))
        if not isinstance(policy,dict) or set(policy)-{'mode','steps','combine'}:raise ValueError('Invalid execution policy')
        mode=policy.get('mode','independent')
        if mode not in ('single','independent','cascade'):raise ValueError('Unknown execution mode')
        if mode=='cascade':steps=policy.get('steps',[])
        else:
            if not isinstance(request.get('model_ids'),list):raise ValueError('model_ids must be a list')
            steps=[dict(model_id=key) for key in request['model_ids']]
        if not isinstance(steps,list):raise ValueError('Cascade steps must be a list')
        if not steps or (mode=='single' and len(steps)!=1):raise ValueError('Specify model_ids or cascade steps')
        seen=set()
        for step in steps:
            if not isinstance(step,dict) or set(step)-{'model_id','when'}:raise ValueError('Invalid execution step')
            key=step['model_id'];self.registry.spec(key)
            if self.registry.spec(key).get('input_policy')!='encoder-layout-v2':raise ValueError('Model input policy differs from scanner policy')
            if key in seen:raise ValueError('A model version can run only once per analysis')
            trigger=step.get('when')
            if trigger:
                if not isinstance(trigger,dict):raise ValueError('Cascade trigger must be an object')
                if trigger.get('model_id') not in seen:raise ValueError('Cascade trigger must reference an earlier step')
                if set(trigger)-{'model_id','minimum_score','maximum_score','flagged'}:raise ValueError('Unknown cascade trigger field')
                for name in ('minimum_score','maximum_score'):
                    if name in trigger and not 0<=trigger[name]<=1:raise ValueError('Invalid cascade score band')
                if trigger.get('minimum_score',0)>trigger.get('maximum_score',1):raise ValueError('Reversed cascade score band')
            seen.add(key)
        evidence_cutoffs=request.get('evidence_cutoffs',{})
        if not isinstance(evidence_cutoffs,dict) or set(evidence_cutoffs)-seen:raise ValueError('Evidence cutoffs must name requested model IDs')
        for value in evidence_cutoffs.values():
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=math.nextafter(1.,math.inf):raise ValueError('Invalid evidence cutoff')
        combination=policy.get('combine','none')
        if combination not in ('none','all','any'):raise ValueError('combine must be none, all or any')
        doc=document(text)
        nominal=request.get('window_words',200)
        planned=windows(doc,nominal,request.get('stride_fraction',.5),request.get('short_text_policy','unsupported'),request.get('form','prose'))
        results={};skipped=[]
        for step in steps:
            key=step['model_id'];trigger=step.get('when')
            if trigger:
                previous=results.get(trigger['model_id'])
                score=previous.get('document_score') if previous else None
                accepted=(score is not None and trigger.get('minimum_score',0)<=score<=trigger.get('maximum_score',1)
                          and ('flagged' not in trigger or previous['flagged']==trigger['flagged']))
                if not accepted:
                    skipped.append(dict(model_id=key,reason='cascade_trigger_not_met'));continue
            before=time.monotonic()
            cutoff=evidence_cutoffs.get(key,self.registry.spec(key).get('cutoff',.5))
            if not math.isfinite(cutoff) or not 0<=cutoff<=math.nextafter(1.,math.inf):raise ValueError('Invalid checkpoint operating point')
            if self.registry.spec(key).get('output_type')=='token_evidence':
                from .token_scanner import aggregate_words
                scores,cache=self.predict_words(key,[w['text'] for w in planned]) if planned else ([],dict(cached_windows=0,new_unique_windows=0))
                analysis=aggregate_words(doc,planned,scores,cutoff,request.get('include_word_scores',False))
            else:
                scores,cache=self.predict(key,[w['text'] for w in planned]) if planned else ([],dict(cached_windows=0,new_unique_windows=0))
                analysis=aggregate(doc,planned,scores,cutoff,request.get('include_word_scores',False))
            analysis['document_classification']=summarize_document(doc,analysis,document_policy)
            results[key]=analysis|dict(
                model=self.registry.public(key),elapsed_seconds=time.monotonic()-before,cache=cache)
        decisions=[r['flagged'] for r in results.values() if r['flagged'] is not None]
        combined=None
        if combination!='none':
            # A skipped/unsupported model cannot silently count as agreement.
            complete=len(decisions)==len(steps)
            combined=dict(rule=combination,complete=complete,flagged=(all(decisions) if combination=='all' else any(decisions)) if complete else None)
        return dict(schema_version=1,protocol_version=PROTOCOL,input_policy=doc['input_policy'],
            input_sha256=doc['text_sha256'],canonical_sha256=digest(doc['canonical']),
            offset_unit='unicode_codepoints',utf16_offsets_included=True,window_words=nominal,
            analysis_settings=dict(window_words=nominal,stride_fraction=request.get('stride_fraction',.5),
                short_text_policy=request.get('short_text_policy','unsupported'),form=request.get('form','prose'),
                document_policy=document_policy,evidence_cutoffs=evidence_cutoffs),
            execution_policy=policy,results=results,skipped=skipped,combined=combined,
            elapsed_seconds=time.monotonic()-started)
