"""Generate independently from frozen content briefs with resumable receipts."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from prose_detector.models.local_llama_server import LlamaServer
from prose_detector.generation.review_and_brief import MODEL as LLAMA
from prose_detector.common.storage import ROOT,check
from prose_detector.generation.structured_generation_briefs import pilot_rows

PROTOCOL='topic-form-matched-v4'

def load_assignments(root,rows):
 for row in rows:
  if not isinstance(row['brief'],str) or not 20<=len(row['brief'].split())<=150:raise ValueError('Invalid frozen topic brief')
 return rows

def generation_prompt(row):
 genre=row['genre']
 instruction={
  'fiction':'Write a prose fiction excerpt. Preserve the stated situation, relationships and narrative perspective.',
  'journalism':'Write an article or opinion-column excerpt about the supplied topic, using reporting or analysis rather than a fictional scene.',
  'expository':'Write explanatory nonfiction about the supplied topic, using explanation or argument rather than a fictional scene.',
  'essays_reviews_memoir':'Write an essay or memoir excerpt of the specified form and perspective about the supplied topic.',
  'correspondence':'Write the body of a letter, without address block, salutation or signature. Preserve the supplied purpose, relationships and requests.'
 }[genre]
 return (instruction+' Use original English wording in approximately 220 words. Output only the passage, without a title, preface, word count or discussion of these instructions. '
  'Match the core subject, broad genre and perspective in the topic brief. Do not imitate a named author. '
  'Prose form: '+row['discourse_mode']+'.\n<topic_brief>\n'+row['brief']+'\n</topic_brief>')

MODELS={
 'llama':(LLAMA,'8eeb52dfb3bb9aefdf9d1ef24b3bdbcfbe82238798c4b918278320b6fcef18fe'),
 'qwen':(ROOT/'models/qwen3.5-9b-gguf/Qwen3.5-9B-Q4_K_M.gguf','03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8'),
 'granite':(ROOT/'models/granite-4.2-3b-gguf/granite-4.2-3b-Q4_K_M.gguf','e0406663965846ae22a403456eb826ccce5f450840491f71952f18a7cb78e7d5'),
}

def overlap(source,generated):
 a=re.findall(r'\w+',source.casefold());b=re.findall(r'\w+',generated.casefold())
 source_grams={tuple(a[i:i+8]) for i in range(len(a)-7)}
 covered=set()
 for i in range(len(b)-7):
  if tuple(b[i:i+8]) in source_grams:covered.update(range(i,i+8))
 return len(covered)/max(1,len(b))

def validate(text,finish,human):
 problems=[];words=len(text.split());copied=overlap(human,text)
 if not 150<=words<=350:problems.append('word_count_outside_150_350')
 if finish!='stop':problems.append('generation_not_completed')
 if copied>.15:problems.append('source_phrase_overlap_above_15_percent')
 if re.search(r'\ufffd|<think>|</think>|as an ai|here is (?:the|a) (?:passage|scene|essay)',text,re.I):problems.append('generation_artifact_or_preface')
 if re.search(r'without inventing|word count check|as requested in|the (?:writing assignment|topic brief|specification)',text,re.I):problems.append('explicit_instruction_artifact')
 if re.match(r"\s*(?:I'm sorry|I am sorry|I (?:can't|cannot|am unable to|won't) (?:write|create|provide|generate))",text,re.I):problems.append('likely_refusal_instead_of_assignment')
 return {'accepted_automatically':not problems,'word_count':words,'copied_eightgram_fraction':copied,'problems':problems,
  'method':'Mechanical length/completion/copy/artifact screen; not an authorship detector or semantic fidelity judgment'}

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--family',choices=MODELS,required=True)
 parser.add_argument('--parallel',type=int,choices=[1,2,4],default=4)
 parser.add_argument('--pilot',action='store_true')
 parser.add_argument('--max-attempts',type=int,default=3)
 parser.add_argument('--max-tokens',type=int,default=650)
 parser.add_argument('--manifest',type=Path,required=True);args=parser.parse_args()
 manifest=json.loads(args.manifest.read_text(encoding='utf-8'))
 if not manifest.get('human_cohort_frozen'):raise ValueError('Human review and splits must be frozen first')
 rows_path=args.manifest.parent/manifest['rows_file'];raw=rows_path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=manifest['rows_sha256']:raise ValueError('Frozen human rows changed')
 rows=[json.loads(l) for l in raw.decode().splitlines()]
 if args.pilot:
  if args.family=='granite':raise ValueError('Held-out family is not used for protocol development')
  rows=pilot_rows(rows)
 if args.family in manifest['held_out_generator_families']:
  rows=[r for r in rows if r['split'] in {'test','source_holdout'}]
 rows=load_assignments(args.manifest.parent,rows)
 check(80*1024**2)
 out=args.manifest.parent/('generation-pilot-v4' if args.pilot else 'generation');out.mkdir(exist_ok=True)
 journal=out/(args.family+'.jsonl');done={};attempts=Counter()
 if journal.exists():
  for line in journal.read_text(encoding='utf-8').splitlines():
   record=json.loads(line);attempts[record['parent_id']]+=1
   if record.get('generation_protocol')!=PROTOCOL:raise ValueError('Refusing to mix generation protocols')
   if record['validation']['accepted_automatically']:done[record['parent_id']]=record
 path,digest=MODELS[args.family]
 # Verify the actual model once per resumed process, including borrowed Ollama weights.
 h=hashlib.sha256()
 with path.open('rb') as stream:
  for block in iter(lambda:stream.read(8*1024**2),b''):h.update(block)
 if h.hexdigest()!=digest:raise ValueError('Generator model hash mismatch')
 start=time.perf_counter();count=0
 with LlamaServer(path,parallel=args.parallel) as server,journal.open('a',encoding='utf-8') as stream:
  with server.opener.open(server.endpoint+'/props') as response:properties=json.load(response)
  runtime_receipt={'family':args.family,'model_sha256':digest,'command':server.command,
   'chat_template_sha256':hashlib.sha256(properties.get('chat_template','').encode()).hexdigest(),
   'parallel_slots':args.parallel,'human_manifest_sha256':hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
   'reproducibility_note':'Seeds and requests retained; continuous batching may cause floating-point scheduling variation.'}
  (out/(args.family+'-runtime-'+str(time.time_ns())+'.json')).write_text(json.dumps(runtime_receipt,indent=2))
  def generate_one(row):
   records=[]
   for attempt in range(attempts[row['id']],args.max_attempts):
    seed=int(hashlib.sha256((row['id']+args.family+str(attempt)).encode()).hexdigest()[:8],16)%2147483647
    prompt=generation_prompt(row)
    result=server.generate(prompt,seed,max_tokens=args.max_tokens,temperature=.8)
    validation=validate(result['text'],result['finish'],row['text'])
    record={'parent_id':row['id'],'generator_family':args.family,'model_sha256':digest,'attempt':attempt,'generation_protocol':PROTOCOL,
     'human_manifest_sha256':hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
     'brief_sha256':hashlib.sha256(row['brief'].encode()).hexdigest(),'prompt':prompt,'result':result,'validation':validation}
    records.append(record)
    if validation['accepted_automatically']:break
   return records
  with ThreadPoolExecutor(max_workers=args.parallel) as executor:
   for records in executor.map(generate_one,[r for r in rows if r['id'] not in done]):
    for record in records:stream.write(json.dumps(record)+'\n')
    stream.flush();count+=1
    if count%20==0:print(json.dumps({'family':args.family,'processed':count,'previously_complete':len(done),'total':len(rows),'elapsed_seconds':time.perf_counter()-start}),flush=True)
 print(json.dumps({'family':args.family,'processed':count,'elapsed_seconds':time.perf_counter()-start}))

if __name__=='__main__':main()
