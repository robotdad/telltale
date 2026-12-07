"""Acquire a pinned Gemma checkpoint and inspect available runtime support."""
from pathlib import Path
import json
from huggingface_hub import snapshot_download

ROOT=Path('/local/telltale/experiments/gemma-layout-v2')
REVISION='24548b62aa021d562695c04aaf7758a1ea47990b'


if __name__=='__main__':
    path=snapshot_download('google/gemma-4-26B-A4B',revision=REVISION,cache_dir=ROOT/'cache',
                           allow_patterns=['*.json','*.safetensors'])
    (ROOT/'checkpoint.json').write_text(json.dumps(dict(model='google/gemma-4-26B-A4B',
                                         revision=REVISION,path=path),indent=2))
    print(path,flush=True)
