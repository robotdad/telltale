"""Validate a model-assisted comparability screen against reviewed train-only pairs."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from prose_detector.models.local_llama_server import LlamaServer
from prose_detector.generation.generate_matched_study import MODELS
from prose_detector.common.storage import ROOT

SCHEMA={'type':'object','properties':{**{key:{'type':'boolean'} for key in
    ['same_subject','same_form','same_perspective','instruction_artifact']},'reason':{'type':'string'}},
    'required':['same_subject','same_form','same_perspective','instruction_artifact','reason'],'additionalProperties':False}

def prompt(pair):
    return ('Compare the two passages as training-data pairs. Do not determine authorship or evaluate literary quality. '
        'Return JSON with same_subject, same_form, same_perspective, instruction_artifact, reason. '
        'same_subject means the same concrete subject/domain, not merely a shared abstract theme. Military operations becoming surgery, '
        'a literary review becoming self-help, or cultural history becoming a laboratory discovery are mismatches. '
        'Different facts, names, causal claims or actor roles within the same actual subject alone are NOT mismatches. '
        'same_form means the same broad prose form: fiction, opinion/reporting, explanation, memoir, letter, or combinations. '
        'same_perspective means matching grammatical narration outside quoted speech: first-person I/we, third-person, impersonal, or mixed. '
        'A first-person narrator changing profession alone is not a grammatical-perspective mismatch. '
        'instruction_artifact means explicit discussion of a writing assignment, instructions, or counting words; ordinary statements about the subject are not artifacts. '
        'Explain any mismatch concretely in at most40 words.\n<reference>\n'+pair['human_text']+
        '\n</reference>\n<candidate>\n'+pair['generated_text']+'\n</candidate>')

def main():
    root=ROOT/'experiments/substantive-v3/frozen';pairs=[];labels={}
    for family in ['qwen','llama']:
        pairs.extend(json.loads(line) for line in (root/f'pilot-review-{family}-v4.jsonl').read_text().splitlines())
        path=root/f'pilot-comparability-{family}-v4.jsonl'
        if path.exists():
            for line in path.read_text().splitlines():
                row=json.loads(line);labels[(family,row['parent_id'])]=row
    path=root/'comparability-screen-pilot.jsonl';completed={}
    if path.exists():
        for line in path.read_text().splitlines():
            record=json.loads(line);completed[(record['family'],record['parent_id'])]=record
    pending=[p for p in pairs if (p['family'],p['parent_id']) not in completed]
    if pending:
        with LlamaServer(MODELS['qwen'][0],parallel=4) as server,path.open('a',encoding='utf-8') as stream:
            def compare(pair):
                request=prompt(pair)
                result=server.generate(request,int(pair['generated_sha256'][:8],16)%2147483647,
                    max_tokens=350,temperature=.1,json_schema=SCHEMA)
                record={'parent_id':pair['parent_id'],'family':pair['family'],
                    'generated_sha256':pair['generated_sha256'],'prompt':request,'result':result,'valid':False}
                try:
                    value=json.loads(result['text'])
                    assert result['finish']=='stop'
                    assert all(type(value[key]) is bool for key in ['same_subject','same_form','same_perspective','instruction_artifact'])
                    accepted=all(value[key] for key in ['same_subject','same_form','same_perspective']) and not value['instruction_artifact']
                    record.update(valid=True,review=value,accepted=accepted)
                except (KeyError,ValueError,TypeError,AssertionError) as error:record['error']=str(error)
                return record
            with ThreadPoolExecutor(max_workers=4) as executor:
                for index,record in enumerate(executor.map(compare,pending)):
                    stream.write(json.dumps(record)+'\n');stream.flush()
                    completed[(record['family'],record['parent_id'])]=record
                    if index%10==0:print(json.dumps({'processed':index+1,'total':len(pending)}),flush=True)
    counts={'reviewed_pairs':0,'correct_accept':0,'correct_reject':0,'missed_rejection':0,'false_rejection':0,'invalid':0}
    mismatches=[]
    for key,record in completed.items():
        if key not in labels:continue
        gold=labels[key];assert gold['generated_sha256']==record['generated_sha256']
        counts['reviewed_pairs']+=1
        if not record['valid']:counts['invalid']+=1;continue
        if record['accepted']==gold['accepted']:
            counts['correct_accept' if gold['accepted'] else 'correct_reject']+=1
        else:
            counts['missed_rejection' if record['accepted'] else 'false_rejection']+=1
            mismatches.append({'family':key[0],'parent_id':key[1],'assistant_accepted':gold['accepted'],
                'model_accepted':record['accepted'],'assistant_reason':gold.get('reason'),'model_reason':record['review']['reason']})
    report={'counts':counts,'mismatches':mismatches,'purpose':'Screen calibration on reviewed training pairs, not detector performance or independent human gold labels'}
    (root/'comparability-screen-pilot-report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
