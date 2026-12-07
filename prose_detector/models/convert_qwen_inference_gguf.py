"""CPU-only direct Q8 conversion of the study's official pinned Qwen checkpoint."""
import hashlib
import json
import os
import subprocess
import sys
import time
from prose_detector.common.storage import ROOT, check

LIMIT = int(2.7 * 1024**3)

def main():
    source = ROOT/'models/qwen3.5-2b'
    converter = ROOT/'runtime/llama.cpp-b12977-converter/convert_hf_to_gguf.py'
    dest = ROOT/'models/qwen3.5-2b-gguf-local'
    dest.mkdir(parents=True, exist_ok=True)
    output = dest/'qwen3.5-2b-Q8_0.gguf'
    if output.exists():
        raise RuntimeError('Refusing to overwrite existing inference artifact')
    receipt = json.loads((source/'acquisition-receipt.json').read_text())
    if receipt['revision'] != '15852e8c16360a2fea060d615a32b45270f8a8fc' or not receipt['complete']:
        raise RuntimeError('Unexpected base checkpoint')
    print(json.dumps(check(LIMIT)), flush=True)
    env = os.environ.copy()
    env.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
               PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    command = [sys.executable,str(converter),str(source),'--outfile',str(output),
               '--outtype','q8_0','--no-nextn']
    start = time.monotonic()
    with (dest/'conversion.log').open('w',encoding='utf-8') as log:
        proc = subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        while proc.poll() is None:
            if output.exists() and output.stat().st_size > LIMIT:
                proc.terminate(); proc.wait()
                raise RuntimeError('Conversion exceeded reserved output allowance')
            time.sleep(2)
    if proc.returncode:
        raise RuntimeError('Conversion failed; inspect conversion.log')
    check()
    with output.open('rb') as stream:
        digest = hashlib.file_digest(stream,'sha256').hexdigest()
    result = {'base_repo':'Qwen/Qwen3.5-2B','base_revision':receipt['revision'],
              'converter_release':'b12977','converter_tree':'1579b02545274244eb159d204218d8dfab37baf0',
              'file':output.name,'bytes':output.stat().st_size,'sha256':digest,'quantization':'Q8_0',
              'license':'Apache-2.0','origin':'local conversion of official HF checkpoint',
              'temporary_inference_asset':True,'gpu_used':False,'command':command,
              'seconds':time.monotonic()-start}
    (dest/'conversion-receipt.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result),flush=True)

if __name__=='__main__':
    main()
