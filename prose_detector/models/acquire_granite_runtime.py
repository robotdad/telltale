"""Acquire pinned official Granite GGUF and portable llama.cpp without running GPU code."""
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request
import zipfile
from prose_detector.common.storage import ROOT, check

TAG = 'b12977'
ZIP_NAME = 'llama-b12977-bin-win-cuda-12.4-x64.zip'
ZIP_BYTES = 375547503
ZIP_SHA = '0a95aeee1a1289fb88b982f40885d9a404a5d924d127c8f8b75e6242a24a9591'
REPO = 'ibm-granite/granite-4.2-3b-GGUF'
REVISION = 'c40945d71cd90f249a56985e8155551a9188dc30'
MODEL_NAME = 'granite-4.2-3b-Q4_K_M.gguf'
MODEL_BYTES = 2244011552
RESERVE = int(2.6 * 1024**3)
ADDITION_LIMIT = int(3.2 * 1024**3)

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'literary-harness-research'}), timeout=90)

def download(url, path, size, digest):
    if path.exists():
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if path.stat().st_size != size or actual != digest:
            raise RuntimeError('Existing artifact does not match expected bytes/hash')
        return
    partial = path.with_suffix(path.suffix+'.partial')
    count = 0; h = hashlib.sha256()
    with request(url) as response, partial.open('wb') as stream:
        while True:
            chunk = response.read(4*1024**2)
            if not chunk:
                break
            count += len(chunk)
            if count > size:
                raise RuntimeError('Response exceeded pinned size')
            stream.write(chunk); h.update(chunk)
            if count % (128*1024**2) == 0:
                print(f'{path.name}: {count//1024**2} MiB', flush=True)
    if count != size or h.hexdigest() != digest:
        raise RuntimeError('Download size/hash mismatch')
    partial.rename(path)

def main():
    runtime = ROOT/'runtime'/('llama.cpp-'+TAG+'-cuda12.4')
    runtime.mkdir(parents=True, exist_ok=True)
    receipt_path = runtime/'acquisition-receipt.json'
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        selected_bytes = receipt['extracted_bytes']
        if receipt['tag'] != TAG or receipt['zip_sha256'] != ZIP_SHA:
            raise RuntimeError('Runtime receipt does not match pinned release')
        for item in receipt['files']:
            target = runtime/item['name']
            if target.resolve().parent != runtime.resolve():
                raise RuntimeError('Unexpected runtime receipt path')
            with target.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if target.stat().st_size != item['bytes'] or digest != item['sha256']:
                raise RuntimeError('Existing runtime file failed verification')
    else:
        check(ZIP_BYTES + RESERVE)
        archive_path = runtime/ZIP_NAME
        download('https://github.com/ggml-org/llama.cpp/releases/download/'+TAG+'/'+ZIP_NAME,
                 archive_path, ZIP_BYTES, ZIP_SHA)
        with zipfile.ZipFile(archive_path) as archive:
            inventory = [{'name':i.filename, 'bytes':i.file_size} for i in archive.infolist()]
            selected = [i for i in archive.infolist() if not i.is_dir() and
                (i.filename.lower().endswith('.dll') or Path(i.filename).name in {'llama-server.exe','llama-cli.exe'})]
            selected_bytes = sum(i.file_size for i in selected)
            (runtime/'archive-inventory.json').write_text(json.dumps(inventory, indent=2))
            if MODEL_BYTES + selected_bytes > ADDITION_LIMIT:
                raise RuntimeError('Model plus extracted runtime exceeds the 3.2 GiB allowance')
            check(selected_bytes + MODEL_BYTES + RESERVE)
            names = [Path(i.filename).name for i in selected]
            if not {'llama-server.exe', 'llama-cli.exe'}.issubset(names):
                raise RuntimeError('Required runtime executables missing')
            if len(names) != len(set(names)):
                raise RuntimeError('ZIP basenames are not unique')
            extracted = []
            for item in selected:
                target = runtime/Path(item.filename).name
                if target.resolve().parent != runtime.resolve():
                    raise RuntimeError('Unexpected extraction destination')
                with archive.open(item) as source, target.open('wb') as destination:
                    shutil.copyfileobj(source, destination)
                with target.open('rb') as stream:
                    digest = hashlib.file_digest(stream,'sha256').hexdigest()
                extracted.append({'name':target.name, 'bytes':target.stat().st_size, 'sha256':digest})
        receipt = {'tag':TAG, 'zip_bytes':ZIP_BYTES, 'zip_sha256':ZIP_SHA,
                   'extracted_bytes':selected_bytes, 'files':extracted, 'executed':False,
                   'cuda_dll_source':str(ROOT/'neural-environment/Lib/site-packages/torch/lib')}
        receipt_path.write_text(json.dumps(receipt, indent=2))
        # This verified, task-owned ZIP is redundant after extraction; retain receipt and inventory.
        assert archive_path.resolve().parent == runtime.resolve()
        archive_path.unlink()
    print(json.dumps({'runtime_ready':True,'extracted_bytes':selected_bytes,'executed':False}),flush=True)
    with request('https://huggingface.co/api/models/'+REPO+'/revision/'+REVISION+'?blobs=true') as response:
        info = json.load(response)
    entry = next(i for i in info['siblings'] if i['rfilename']==MODEL_NAME)
    if info['sha'] != REVISION or entry['size'] != MODEL_BYTES:
        raise RuntimeError('Pinned model metadata mismatch')
    digest = entry['lfs']['sha256']
    model_dir = ROOT/'models/granite-4.2-3b-gguf'
    model_dir.mkdir(parents=True, exist_ok=True)
    check((0 if (model_dir/MODEL_NAME).exists() else MODEL_BYTES) + RESERVE)
    download('https://huggingface.co/'+REPO+'/resolve/'+REVISION+'/'+MODEL_NAME,
             model_dir/MODEL_NAME, MODEL_BYTES, digest)
    model_receipt = {'repo':REPO,'revision':REVISION,'file':MODEL_NAME,'bytes':MODEL_BYTES,
                     'sha256':digest,'license':'Apache-2.0','gated':False,'executed':False}
    (model_dir/'acquisition-receipt.json').write_text(json.dumps(model_receipt,indent=2))
    print(json.dumps(model_receipt),flush=True)

if __name__ == '__main__':
    main()
