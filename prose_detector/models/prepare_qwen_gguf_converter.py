"""Download only pinned official llama.cpp conversion source; never execute GPU work."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
from prose_detector.models.acquire_granite_runtime import request
from prose_detector.common.storage import ROOT, check

TAG = 'b12977'
TREE = '1579b02545274244eb159d204218d8dfab37baf0'
DEST = ROOT/'runtime'/('llama.cpp-'+TAG+'-converter')

def main():
    with request('https://api.github.com/repos/ggml-org/llama.cpp/git/trees/'+TAG+'?recursive=1') as r:
        tree = json.load(r)
    if tree['sha'] != TREE or tree.get('truncated'):
        raise RuntimeError('Unexpected source tree')
    selected = [x for x in tree['tree'] if x['type']=='blob' and
        (x['path'].startswith(('conversion/', 'gguf-py/')) or
         x['path'] in {'convert_hf_to_gguf.py', 'LICENSE'})]
    check(sum(x['size'] for x in selected))
    def fetch(item):
        path = DEST/item['path']
        if not path.resolve().is_relative_to(DEST.resolve()):
            raise RuntimeError('Unexpected source path: '+str(path.resolve())+' root: '+str(DEST.resolve()))
        if path.exists():
            data = path.read_bytes()
        else:
            with request('https://raw.githubusercontent.com/ggml-org/llama.cpp/'+TAG+'/'+item['path']) as r:
                data = r.read(item['size']+1)
        digest = hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        if len(data) != item['size'] or digest != item['sha']:
            raise RuntimeError('Source blob verification failed')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return {'path':item['path'],'bytes':len(data),'git_blob_sha1':digest,
                'sha256':hashlib.sha256(data).hexdigest()}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        files = list(pool.map(fetch, selected))
    receipt = {'release':TAG,'tree':TREE,'files':files}
    (DEST/'acquisition-receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps({'source_root':str(DEST),'files':len(files),'bytes':sum(x['bytes'] for x in files)}))

if __name__=='__main__':
    main()
