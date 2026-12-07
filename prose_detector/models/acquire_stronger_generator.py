"""Bounded replacement of the temporary 2B generator by a pinned 9B GGUF."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
import urllib.request
from prose_detector.models.acquire_granite_runtime import request
from prose_detector.common.storage import ROOT,check

def download(url,path,size,digest):
    if path.exists():
        with path.open('rb') as stream:
            if path.stat().st_size!=size or hashlib.file_digest(stream,'sha256').hexdigest()!=digest:
                raise ValueError('Existing model fails verification')
        return
    partial=path.with_suffix(path.suffix+'.partial')
    # Workers write disjoint ranges into one bounded temporary file; no duplicate
    # multi-gigabyte intermediate files. Final whole-file hash is mandatory.
    with partial.open('wb') as stream:stream.truncate(size)
    chunk_size=64*1024**2
    ranges=[(start,min(start+chunk_size,size)-1) for start in range(0,size,chunk_size)]
    def fetch(bounds):
        start,end=bounds
        request=urllib.request.Request(url,headers={'User-Agent':'literary-harness-research','Range':f'bytes={start}-{end}'})
        with urllib.request.urlopen(request,timeout=120) as response:
            if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{end}/{size}':
                raise ValueError('Server did not honor the bounded byte range')
            count=0
            with partial.open('r+b') as stream:
                stream.seek(start)
                while block:=response.read(min(4*1024**2,end-start+1-count)):
                    stream.write(block);count+=len(block)
                    if count==end-start+1:break
            if count!=end-start+1:raise ValueError('Short range response')
        return count
    completed=0
    with ThreadPoolExecutor(max_workers=8) as executor:
        for count in executor.map(fetch,ranges):
            completed+=count
            print(f'Verified range lengths: {completed//1024**2} MiB / {size//1024**2} MiB',flush=True)
    with partial.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:raise ValueError('Downloaded whole-file hash mismatch')
    partial.rename(path)

def main():
    repo='unsloth/Qwen3.5-9B-GGUF';name='Qwen3.5-9B-Q4_K_M.gguf'
    with request('https://huggingface.co/api/models/'+repo+'?blobs=true') as response:
        metadata=json.load(response)
    entry=next(row for row in metadata['siblings'] if row['rfilename']==name)
    revision=metadata['sha'];size=entry['size'];digest=entry['lfs']['sha256']
    if size>6*1024**3 or digest!='03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8':
        raise ValueError('Published model size/hash differs from inspected release')
    target=ROOT/'models/qwen3.5-9b-gguf';target.mkdir(exist_ok=True)
    receipt={'repo':repo,'revision':revision,'filename':name,'bytes':size,'sha256':digest,
        'publisher':'Unsloth quantization of Qwen/Qwen3.5-9B; not an official Qwen GGUF',
        'reason':'Test stronger source-grounded briefing and generation after v1 fidelity failure',
        'study_gib_cap':26,'free_gib_reserve':200,'corpus_gib_cap':2}
    (target/'acquisition-plan.json').write_text(json.dumps(receipt,indent=2))
    old=ROOT/'models/qwen3.5-2b-gguf-local/qwen3.5-2b-Q8_0.gguf'
    if old.exists():
        if not old.resolve().is_relative_to(ROOT.resolve()):raise ValueError('Deletion target outside study')
        with old.open('rb') as stream:old_hash=hashlib.file_digest(stream,'sha256').hexdigest()
        if old.stat().st_size!=2012010592 or old_hash!='253110cec6806c553e8ae94b213f9fa66289ad109078573494c39157ca1e7631':
            raise ValueError('Temporary asset no longer matches verified file')
        old.unlink()
        (target/'replaced-asset.json').write_text(json.dumps({'path':str(old),'sha256':old_hash,'bytes':2012010592,
            'reason':'Rejected generation protocol; original HF classifier weights retained'},indent=2))
    existing=target/(name+'.partial')
    check(max(0,size-(existing.stat().st_size if existing.exists() else 0))+3*1024**3)
    print(json.dumps(receipt),flush=True)
    download('https://huggingface.co/'+repo+'/resolve/'+revision+'/'+name,target/name,size,digest)
    receipt['verified']=True
    (target/'acquisition-receipt.json').write_text(json.dumps(receipt,indent=2))
    print('Stronger generator download verified',flush=True)

if __name__=='__main__':main()
