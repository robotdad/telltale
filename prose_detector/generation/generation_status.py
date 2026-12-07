"""Report saved six-model outputs, not merely launched work."""
from collections import Counter
import hashlib
import json
from prose_detector.common.storage import ROOT


def main():
    folder = ROOT/'experiments/length-v1/generation-v1'
    expected = {json.loads(l)['id'] for p in folder.glob('briefing-input-*.jsonl') for l in p.read_text(encoding='utf-8').splitlines()}
    briefs = {}
    for p in folder.glob('briefs-*.jsonl'):
        for line in p.read_bytes().split(b'\n')[:-1]:
            row = json.loads(line)
            briefs[row['id']] = row
    report = {'target_sources':len(expected),'briefs_ready':len(briefs),'training_started':False,'models':{}}
    for family in ('sol','terra','luna','opus','sonnet','haiku'):
        paths = (folder/'openai'/family).glob('long-*.json') if family in ('sol','terra','luna') else (folder/'claude'/family).glob('*/sample.json')
        valid = set(); errors = []; lengths = []
        for path in paths:
            try:
                row = json.loads(path.read_text(encoding='utf-8-sig'))
                source_id = row['id']
                assert source_id in expected and source_id not in valid
                assert row['brief_sha256'] == hashlib.sha256(briefs[source_id]['brief'].encode()).hexdigest()
                assert row['generator_family'] == family
                assert all(row[key] == briefs[source_id][key] for key in ('bundle_id','genre','split'))
                assert row['text'].strip()
                assert row['words'] == len(row['text'].split())
                if 'text_sha256' in row:
                    assert row['text_sha256'] == hashlib.sha256(row['text'].encode()).hexdigest()
                valid.add(source_id);lengths.append(row['words'])
            except (ValueError,KeyError,AssertionError) as error:
                errors.append({'file':str(path),'error':type(error).__name__})
        status_path = folder/('openai' if family in ('sol','terra','luna') else 'claude')/f'{family}-status.json'
        try:worker = json.loads(status_path.read_text(encoding='utf-8'))
        except (ValueError,OSError):worker = {}
        if family in ('opus','sonnet','haiku'):
            parts = list((folder/'claude').glob(f'{family}-p*-status.json'))
            if parts:
                states = [json.loads(p.read_text(encoding='utf-8'))['state'] for p in sorted(parts)]
                worker = {'state':'; '.join(states)}
        else:
            parts = list((folder/'openai').glob(f'{family}-cli-p*-status.json'))
            if not parts:
                parts = list((folder/'openai').glob(f'{family}*-status.json'))
            if parts:
                states = [json.loads(p.read_text(encoding='utf-8'))['state'] for p in sorted(parts)]
                worker = {'state':'; '.join(states)}
        refused = set()
        for path in (folder/'claude'/family).glob('*/refusal.json'):
            row = json.loads(path.read_text(encoding='utf-8'))
            assert row['id'] in expected and row['id'] not in valid
            refused.add(row['id'])
        report['models'][family] = {'saved_valid':len(valid),'refused':len(refused),
            'remaining':len(expected)-len(valid)-len(refused),
            'words_min_max':[min(lengths),max(lengths)] if lengths else None,'record_errors':errors,
            'worker_state':worker.get('state','not reported')}
    report['total_saved_valid'] = sum(r['saved_valid'] for r in report['models'].values())
    report['target_outputs'] = 6*len(expected)
    report['complete'] = report['total_saved_valid'] == report['target_outputs']
    report['total_refused'] = sum(r['refused'] for r in report['models'].values())
    report['collection_finished'] = all(r['remaining']==0 and not r['record_errors'] for r in report['models'].values())
    (folder/'generation-status.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
