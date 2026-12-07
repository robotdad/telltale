"""Inspect optimization on development only; never reads calibration/test text into a model."""
import argparse
import hashlib
import json
from pathlib import Path
from prose_detector.training.train_study import ModelArm,load_manifest,verify_restored_scores,policy_from_receipt
from prose_detector.evaluation.score_study import metrics

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True)
 parser.add_argument('--run',type=Path,required=True);args=parser.parse_args()
 import torch
 manifest,rows=load_manifest(args.manifest)
 receipt=json.loads((args.run/'training-receipt.json').read_text())
 assert receipt['complete'] and receipt['manifest_sha256']==hashlib.sha256(args.manifest.read_bytes()).hexdigest()
 selected=[r for r in rows if r['split']=='development']
 policy=policy_from_receipt(receipt)
 arm=ModelArm(receipt['arm'],policy['window_words'],policy['max_tokens']);arm.restore(args.run/'checkpoint');arm.model.eval();scored=[]
 restored=verify_restored_scores(arm,rows,receipt)
 with torch.inference_mode():
  for start in range(0,len(selected),2):
   batch=selected[start:start+2]
   with torch.autocast('cuda',dtype=torch.bfloat16):scores=arm.score(batch)
   scored.extend({k:r.get(k) for k in ['id','label','source','genre','generator_family','evaluation_cluster']}|{'machine_score':float(s)} for r,s in zip(batch,scores))
 report={'partition':'development','threshold':.5,'threshold_not_calibrated':True,'metrics':metrics(scored,.5),
  'final_test_scored':False,'calibration_scored':False,'checkpoint_roundtrip':restored,'input_policy':arm.input_policy}
 (args.run/'development-inspection.json').write_text(json.dumps(report,indent=2))
 (args.run/'development-inspection-predictions.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in scored))
 print(json.dumps(report,indent=2))

if __name__=='__main__':main()
