"""Source-grounded generation assignments, separate from immutable human splits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from prose_detector.models.local_llama_server import LlamaServer
from prose_detector.common.storage import ROOT
MODEL=ROOT/'models/qwen3.5-9b-gguf/Qwen3.5-9B-Q4_K_M.gguf'
MODEL_SHA='03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8'

VERSION = 'grounded-claims-v2'
SCHEMA={'type':'object','properties':{
    'subject':{'type':'string'},'perspective':{'type':'string','enum':['first-person','third-person','impersonal','mixed']},
    'form':{'type':'string'},'facts':{'type':'array','minItems':3,'maxItems':6,
        'items':{'type':'object','properties':{'fact':{'type':'string'},'evidence':{'type':'string'}},
            'required':['fact','evidence'],'additionalProperties':False}}},
    'required':['subject','perspective','form','facts'],'additionalProperties':False}

def evidence_span(source,evidence):
    def tokens(text):
        return [(unicodedata.normalize('NFKC',m.group()).casefold().replace('’',"'").replace('`',"'"),m.start(),m.end())
            for m in re.finditer(r"\w+(?:['’`]\w+)*",text)]
    original=tokens(source);quoted=tokens(evidence);needle=[item[0] for item in quoted]
    if not needle:raise ValueError('Empty evidence')
    for start in range(len(original)-len(needle)+1):
        if [item[0] for item in original[start:start+len(needle)]]==needle:
            return [original[start][1],original[start+len(needle)-1][2]]
    raise ValueError('Evidence words are not a contiguous source span')

def validate_result(result,row):
    value=json.loads(result['text'])
    assert result['finish']=='stop', 'Incomplete structured response'
    assert all(isinstance(value[k],str) and value[k].strip() for k in ['subject','perspective','form'])
    assert 3<=len(value['facts'])<=6
    for fact in value['facts']:
        assert isinstance(fact['fact'],str) and 1<=len(fact['fact'].split())<=40
        assert isinstance(fact['evidence'],str) and 4<=len(fact['evidence'].split())<=100
        start,end=evidence_span(row['text'],fact['evidence'])
        fact['source_span']=[start,end];fact['source_evidence']=row['text'][start:end]
    return value


def pilot_rows(rows):
    groups = defaultdict(list)
    for row in rows:
        if row['split'] == 'train':
            groups[(row['genre'],row.get('subgenre',''))].append(row)
    selected = []
    for genre, members in sorted(groups.items()):
        members.sort(key=lambda row: hashlib.sha256((row['id']+'brief-pilot-v2').encode()).hexdigest())
        selected.extend(members[:5])
    return selected


def assignment(value):
    return ('Subject: '+value['subject']+'\nPerspective: '+value['perspective']+
        '\nForm: '+value['form']+'\nRequired content:\n'+'\n'.join('- '+item['fact'] for item in value['facts']))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pilot',action='store_true');args=parser.parse_args()
    root=ROOT/'experiments/substantive-v3/frozen'
    humans=[json.loads(line) for line in (root/'humans.jsonl').read_text().splitlines()]
    rows=pilot_rows(humans) if args.pilot else humans
    path=root/'structured-brief-journal-v2.jsonl';done={};attempts=defaultdict(int)
    latest={}
    if path.exists():
        for line in path.read_text().splitlines():
            record=json.loads(line);attempts[record['parent_id']]+=1
            latest[record['parent_id']]=record
        with path.open('a',encoding='utf-8') as stream:
            for row in rows:
                record=latest.get(row['id'])
                if not record:continue
                try:
                    value=validate_result(record['result'],row)
                except (KeyError,ValueError,TypeError,AssertionError):continue
                if record.get('validation_version')!='contiguous-word-evidence-v2':
                    updated={**record,'valid':True,'structured':value,'assignment':assignment(value),
                        'validation_version':'contiguous-word-evidence-v2',
                        'revalidation_note':'Same raw model response; punctuation and quote normalization allowed; original source offsets retained'}
                    updated.pop('error',None);stream.write(json.dumps(updated)+'\n');record=updated
                done[row['id']]=record
    pending=[r for r in rows if r['id'] not in done]
    if not pending:print('All requested structured briefs recorded');return
    with MODEL.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=MODEL_SHA:raise ValueError('Brief model hash mismatch')
    with LlamaServer(MODEL,parallel=4) as server,path.open('a',encoding='utf-8') as stream:
        def prepare(row):
            prompt=('Extract an accurate assignment specification from the source passage. This is analysis, not creative writing. '
                'Return only JSON with subject (one sentence), perspective (first-person, third-person, impersonal or mixed), '
                'form (a short description of the actual prose form), and facts (3 to 6 objects with fact and evidence strings). '
                'Each fact must preserve a central stated event, relationship, argument, or conclusion, including negation and uncertainty. '
                'Give names and roles accurately; distinguish a narrator from people discussed. Do not guess dates, identities, motives, or outcomes. '
                'For nonfiction preserve the actual conclusion, not merely its topic; do not turn it into a fictional scene. '
                'For fiction preserve the situation and perspective without inventing events. '
                'Each evidence string should be a short exact contiguous quotation of 8 to 25 words from the source supporting that fact. Never insert ellipses or change words in evidence. '
                'Paraphrase the fact itself. Keep each fact under 35 words. Do not put instructions or style judgments in facts. '
                'Known genre: '+row.get('subgenre',row['genre'])+'.\n<SOURCE>\n'+row['text']+'\n</SOURCE>')
            seed=(int(hashlib.sha256(row['id'].encode()).hexdigest()[:8],16)+attempts[row['id']]*104729)%2147483647
            result=server.generate(prompt,seed,max_tokens=1000,temperature=.1,json_schema=SCHEMA)
            record={'parent_id':row['id'],'source_sha256':hashlib.sha256(row['text'].encode()).hexdigest(),
                'version':VERSION,'model_sha256':MODEL_SHA,'prompt':prompt,'result':result,'valid':False}
            try:
                value=validate_result(result,row)
                record.update(valid=True,structured=value,assignment=assignment(value),validation_version='contiguous-word-evidence-v2')
            except (KeyError,ValueError,TypeError,AssertionError) as error:
                record['error']=str(error)
            return record
        with ThreadPoolExecutor(max_workers=4) as executor:
            for index,record in enumerate(executor.map(prepare,pending)):
                stream.write(json.dumps(record)+'\n');stream.flush()
                if index%20==0:print(json.dumps({'processed':index+1,'pending':len(pending),'valid':record['valid']}),flush=True)
    print(json.dumps({'processed':len(pending),'pilot':args.pilot}))


if __name__=='__main__':main()
