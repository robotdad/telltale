"""Acquire only the pinned decision checkpoint and its tokenizer/config files."""
import os
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['HF_HUB_DISABLE_XET'] = '1'
os.environ['HF_HUB_DOWNLOAD_TIMEOUT'] = '90'
from huggingface_hub import snapshot_download
from prose_detector.common.storage import ROOT, check

if __name__ == '__main__':
    check(2100 * 1024**2)
    path = snapshot_download('fastino/GLiNER2.5-Decide',
        revision='9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90',
        local_dir=ROOT/'models/gliner2.5-decide',
        allow_patterns=['model.safetensors', 'config.json', 'encoder_config/config.json',
                        'tokenizer.json', 'special_tokens_map.json', 'tokenizer_config.json', 'README.md'],
        max_workers=2)
    print(path, flush=True)
