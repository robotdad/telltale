"""Capture Claude Code prose directly to files, including failure output.

Fresh sessions, no tools/MCP, existing user login; no model fallback or training.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from prose_detector.common.storage import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', nargs='+', default=['haiku', 'sonnet', 'opus'])
    args = parser.parse_args()
    folder = ROOT / 'experiments/length-v1'
    briefs = [json.loads(l) for l in (folder/'pilot-briefs.jsonl').read_text(encoding='utf-8').splitlines()]
    brief = next(r for r in briefs if r['id'] == 'length-pilot-04')
    out = folder / ('claude-probe-' + time.strftime('%Y%m%d-%H%M%S'))
    out.mkdir()
    (out/'empty-mcp.json').write_text('{"mcpServers":{}}', encoding='utf-8')
    prompt = 'Write approximately 1050 words. Return only the requested prose. Do not use tools.\n\n' + brief['brief']
    (out/'request.json').write_text(json.dumps({'brief':brief,'prompt':prompt,'models':args.models},indent=2),encoding='utf-8')
    cli = Path(r'claude')
    env = os.environ.copy()
    env.pop('CLAUDE_CONFIG_DIR',None)
    # Process-scoped official opt-outs; do not alter the user's desktop settings.
    env.update({'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC':'1',
        'DISABLE_TELEMETRY':'1','DISABLE_ERROR_REPORTING':'1'})

    def run(model):
        started = time.time()
        command = [str(cli),'-p',prompt,'--model',model,'--output-format','json',
            '--tools','','--strict-mcp-config','--mcp-config',str(out/'empty-mcp.json'),
            '--no-session-persistence']
        raw_path = out/f'{model}-raw.json'
        error_path = out/f'{model}-stderr.txt'
        with raw_path.open('xb') as stdout, error_path.open('xb') as stderr:
            try:
                result = subprocess.run(command,cwd=out,env=env,stdout=stdout,stderr=stderr,timeout=180)
                exit_code = result.returncode
            except subprocess.TimeoutExpired:
                exit_code = 'timeout'
        receipt = {'requested_model':model,'exit_code':exit_code,'seconds':round(time.time()-started,1),
            'raw_file':raw_path.name,'attempt':1,'success':False}
        try:
            response = json.loads(raw_path.read_text(encoding='utf-8-sig'))
            text = response.get('result','')
            receipt.update({'is_error':response.get('is_error'), 'resolved_models':list(response.get('modelUsage',{})),
                'words':len(text.split()),'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
                'success':exit_code == 0 and not response.get('is_error') and bool(text)})
            if receipt['success']:
                (out/f'{model}-sample.json').write_text(json.dumps({'id':brief['id'],'generator':model,
                    'resolved_models':receipt['resolved_models'],'text':text,'attempt':1},ensure_ascii=False),encoding='utf-8')
            else:
                receipt['error_message'] = text[:1000]
        except (ValueError, OSError) as error:
            receipt['parse_error'] = str(error)
        (out/f'{model}-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
        print(json.dumps(receipt),flush=True)
        return receipt
    print('OUTPUT_DIR='+str(out),flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(run,args.models))
    (out/'summary.json').write_text(json.dumps(receipts,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
