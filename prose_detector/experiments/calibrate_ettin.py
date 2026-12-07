"""Fit and freeze the prespecified one-variable calibrators on reserved margins."""
import json
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from prose_detector.common.paths import REPO_ROOT


def main():
    root=REPO_ROOT/'data/experiments/encoder-ettin-layout-v2/calibration'
    outputs=[]
    for length in (200,500,1000):
        rows=[json.loads(s) for s in (root/f'predictions-{length}.jsonl').read_text().splitlines()]
        if len(rows)!=918 or sum(r['label']==0 for r in rows)!=100 or any(r['split']!='calibration' for r in rows):
            raise ValueError('Wrong calibration population')
        x=np.array([[r['margin']] for r in rows])
        y=np.array([r['label'] for r in rows])
        model=LogisticRegression(C=1,solver='lbfgs',max_iter=1000,random_state=42).fit(x,y)
        scores=model.predict_proba(x)[:,1]
        humans=np.sort(scores[y==0])[::-1]
        threshold=float(np.nextafter(humans[5],np.inf))
        fp=int(sum(scores[y==0]>=threshold))
        tp=int(sum(scores[y==1]>=threshold))
        assert fp<=5
        outputs.append(dict(length=length,coefficient=float(model.coef_[0,0]),intercept=float(model.intercept_[0]),
                            input='logit_generated_minus_logit_human',threshold=threshold,
                            humans=100,generated=818,false_positives=fp,true_positives=tp,
                            sensitivity=tp/818,observed_human_fpr=fp/100))
    result=dict(status='calibrators_frozen',classifier_weights_changed=False,
                method='LogisticRegression C=1, no class weights; next float above sixth-highest calibrated human score',
                calibration_population='100 human and 818 generated',results=outputs)
    dest=root/'calibrators.json'
    if dest.exists():
        if json.loads(dest.read_text())!=result:
            raise ValueError('Existing calibration differs')
    else:
        dest.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
