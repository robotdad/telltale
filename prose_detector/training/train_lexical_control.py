"""Lexical shortcut control on exactly the neural arms' two-epoch exposure."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from prose_detector.training.train_study import load_manifest,epoch_rows,normalized_window
from prose_detector.evaluation.score_study import threshold_for_humans,metrics
from prose_detector.common.storage import check

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True)
 parser.add_argument('--output',type=Path,required=True)
 parser.add_argument('--window-words',type=int,default=0,help='0 preserves full passages; match the neural run policy')
 args=parser.parse_args()
 if args.window_words < 0:raise ValueError('window-words cannot be negative')
 window_words=args.window_words or None
 manifest,rows=load_manifest(args.manifest);check(50*1024**2)
 from sklearn.feature_extraction.text import TfidfVectorizer
 from sklearn.linear_model import LogisticRegression
 import joblib
 exposure=epoch_rows(rows,0,42)+epoch_rows(rows,1,42)
 vectorizer=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=50000,sublinear_tf=True)
 features=vectorizer.fit_transform([normalized_window(r['text'],window_words) for r in exposure])
 model=LogisticRegression(C=1,max_iter=1500,random_state=42)
 model.fit(features,[r['label'] for r in exposure])
 if any(model.n_iter_>=1500):raise RuntimeError('Control optimization did not converge')
 args.output.mkdir(parents=True,exist_ok=False)
 joblib.dump({'vectorizer':vectorizer,'model':model,'window_words':window_words},args.output/'lexical-control.joblib')
 def score(split):
  selected=[r for r in rows if r['split']==split]
  scores=model.predict_proba(vectorizer.transform([normalized_window(r['text'],window_words) for r in selected]))[:,1]
  results=[{k:r.get(k) for k in ['id','parent_id','split','source','genre','generator_family','evaluation_cluster','label']}|{'machine_score':float(s)} for r,s in zip(selected,scores)]
  (args.output/(split+'-predictions.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in results))
  return results
 calibration=score('calibration');threshold=threshold_for_humans([r['machine_score'] for r in calibration if r['label']==0])
 (args.output/'frozen-threshold.json').write_text(json.dumps({'threshold':threshold,'calibration':metrics(calibration,threshold)},indent=2))
 report={'role':'Lexical shortcut control, not the proposed main detector','manifest_sha256':hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
  'features':features.shape[1],'training_exposures':len(exposure),'threshold':threshold,'partitions':{},'window_words':window_words}
 for split in ['development','test','source_holdout']:
  scored=score(split);slices=defaultdict(list)
  for row in scored:
   for field in ['source','genre','generator_family']:slices[field+':'+str(row[field])].append(row)
  report['partitions'][split]={'overall':metrics(scored,threshold),'slices':{k:metrics(v,threshold) for k,v in slices.items()}}
 names=vectorizer.get_feature_names_out();weights=model.coef_[0];order=weights.argsort()
 report['largest_human_features']=[{'feature':names[i],'coefficient':float(weights[i])} for i in order[:30]]
 report['largest_machine_features']=[{'feature':names[i],'coefficient':float(weights[i])} for i in order[-30:][::-1]]
 (args.output/'report.json').write_text(json.dumps(report,indent=2))
 print(json.dumps({'features':features.shape[1],'training_exposures':len(exposure),'complete':True}))

if __name__=='__main__':main()
