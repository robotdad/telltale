"""Pin and budget-check the proposed decoder checkpoint before downloading."""
import os
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['HF_HUB_DISABLE_XET'] = '1'
os.environ['HF_HUB_DOWNLOAD_TIMEOUT'] = '90'
import json
from huggingface_hub import HfApi, snapshot_download
from prose_detector.common.storage import ROOT, check

if __name__ == '__main__':
    repo = 'Qwen/Qwen3.5-2B'
    api = HfApi()
    info = api.model_info(repo, files_metadata=True)
    files = [f for f in info.siblings if f.rfilename.endswith('.safetensors') or f.rfilename in
        {'config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json',
         'model.safetensors.index.json','README.md','vocab.json','merges.txt'}]
    if any(f.size is None for f in files):
        raise RuntimeError('Cannot establish download size')
    total = sum(f.size for f in files)
    if total > 6*1024**3:
        raise RuntimeError('Decoder exceeds six GiB checkpoint allowance')
    # Reserve one additional GiB for the concurrent corpus acquisition.
    check(total + 1024**3)
    out = ROOT/'models/qwen3.5-2b'
    out.mkdir(parents=True, exist_ok=True)
    manifest = {'model': repo, 'revision': info.sha, 'expected_bytes': total,
        'files': [{'name': f.rfilename, 'bytes': f.size} for f in files], 'complete': False}
    (out/'acquisition-receipt.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest), flush=True)
    snapshot_download(repo, revision=info.sha, local_dir=out,
        allow_patterns=[f.rfilename for f in files], max_workers=2)
    manifest['complete'] = True
    (out/'acquisition-receipt.json').write_text(json.dumps(manifest, indent=2))
    print('Decoder checkpoint acquisition complete', flush=True)
