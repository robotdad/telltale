"""Frozen-model, new-publication challenge with reviewed shared briefs."""
from prose_detector.common.paths import CONFIG_DIR
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from prose_detector.common.storage import ROOT, check
from prose_detector.models.local_model import Ollama

RUN = ROOT / 'experiments/generalization-v2'
MODELS = ['llama3.1:latest', 'llama2:latest', 'tinyllama:latest']


def freeze():
    candidates = {r['challenge_id']: r for r in json.loads((RUN/'candidates.json').read_text())}
    specs = json.loads((CONFIG_DIR / 'challenge_specs.json').read_text(encoding='utf-8'))
    old = json.loads((ROOT/'experiments/contemporary-v1/human-manifest.json').read_text())
    old_authors = {a for r in old for a in r['author_ids']}
    rows = []
    for spec in specs:
        r = candidates[spec['id']]
        raw = Path(r['raw_path']).read_bytes()
        source = ' '.join(raw.decode('utf-8-sig').split())
        text = r['challenge_text']
        if spec['id'] == 'fec3f7556bef':
            text = source[source.index('Outside of EuroDisney'):source.index('Marsailles French.')+len('Marsailles French.')]
        elif spec['id'] == '8a58045a89de':
            text = source[source.index('The changes we examine in retailing'):source.index('Five Decades of Change')].strip()
        elif spec['id'] == '2868c06ff657':
            text = text[:text.index('The preamble')].strip()
        elif spec['id'] == 'fec6d6fbccc0':
            text = text[text.index('Yet the bacterium'):]
        assert len(text.split()) >= 100
        start = source.index(text)
        authors = {a.casefold().strip() for a in r['authors']}
        assert not authors & old_authors
        assert hashlib.sha256(raw).hexdigest() == r['raw_sha256']
        rows.append({**r, 'text': text, 'brief': spec, 'author_ids': sorted(authors),
            'publication': 'Slate' if '/slate/' in r['archive_member'] else 'Eggan fiction' if '/eggan/' in r['archive_member'] else 'OUP nonfiction',
            'source_normalized_offsets': [start,start+len(text)],
            'review': 'Assistant read exact passage and checked structured brief against it; no external fact verification',
            'split': 'challenge-only; never train or tune', 'provenance_grade': 'B'})
    target = RUN/'frozen-manifest.json'
    with target.open('x',encoding='utf-8') as f: json.dump(rows,f,indent=2)
    print('Frozen',len(rows),'new-author challenge passages')


def generate(endpoint):
    rows = json.loads((RUN/'frozen-manifest.json').read_text())
    manifest_hash = hashlib.sha256((RUN/'frozen-manifest.json').read_bytes()).hexdigest()
    check(100*1024**2)
    journal = RUN/'generations.jsonl'
    completed = [json.loads(l) for l in journal.read_text().splitlines()] if journal.exists() else []
    assert all(g['manifest_sha256']==manifest_hash for g in completed)
    keys = {(g['challenge_id'],g['model'],g['condition']) for g in completed}
    for model_name in MODELS:
        model = Ollama(endpoint,model_name)
        assert all(g['digest']==model.digest for g in completed if g['model']==model_name)
        for condition in (['facts','voice'] if model_name=='llama3.1:latest' else ['facts']):
            for i,r in enumerate(rows):
                key=(r['challenge_id'],model_name,condition)
                if key in keys: continue
                if shutil.disk_usage(ROOT).free < 200*1024**3: raise RuntimeError('Storage reserve reached')
                brief=r['brief']
                prompt=('Write one standalone paragraph of 160 to 190 words from this checked brief. '
                    'Use only the supplied facts or fictional details. Preserve uncertainty and opinions as opinions. '
                    'Do not invent names, events, dates, quotations or personal experiences. '
                    'Output only the paragraph, with no title, label, notes or discussion of the assignment.\n'
                    'Topic: '+brief['topic']+'\nDetails:\n- '+'\n- '.join(brief['facts'])+
                    '\nConstraints: '+brief['avoid'])
                if condition=='voice': prompt+='\nVoice and perspective: '+brief['voice']
                result=model.generate(prompt,22000+i,500)
                result.update(challenge_id=r['challenge_id'],condition=condition,manifest_sha256=manifest_hash)
                result['text']=' '.join(result['text'].split())
                with journal.open('a',encoding='utf-8') as f:f.write(json.dumps(result)+'\n')
                print(model_name,condition,i+1,'/',len(rows),len(result['text'].split()),'words',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['freeze','generate']);p.add_argument('--endpoint',default='http://127.0.0.1:11543');a=p.parse_args()
    freeze() if a.command=='freeze' else generate(a.endpoint)
