"""Verify a private Hub revision by fresh download and synthetic offline inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def digest(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b''):value.update(block)
    return value.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-id',required=True)
    parser.add_argument('--revision',required=True)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True,help='New private verification directory, never overwritten')
    args=parser.parse_args()
    if args.out.exists():raise FileExistsError('Preserve prior verification')
    args.out.mkdir(parents=True,mode=0o700)
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from prose_detector.provenance.export_hf import verify_bundle
    from prose_detector.provenance.verify_hf import synthetic_inputs
    from huggingface_hub import HfApi,hf_hub_download,snapshot_download,ModelCard
    from huggingface_hub.errors import HfHubHTTPError

    started=time.monotonic()
    api=HfApi()
    info=api.model_info(args.repo_id,revision=args.revision)
    if info.private is not True or info.sha!=args.revision:
        raise ValueError('Expected the exact private model revision')
    try:
        HfApi(token=False).model_info(args.repo_id,revision=args.revision)
    except HfHubHTTPError as error:
        anonymous_status=error.response.status_code
        if anonymous_status not in (401,403,404):raise
    else:raise ValueError('Anonymous model metadata unexpectedly accessible')
    cache=args.out/'download-cache'
    remote_manifest=Path(hf_hub_download(args.repo_id,'export-manifest.json',revision=args.revision,cache_dir=cache))
    if digest(remote_manifest)!=digest(args.reference/'export-manifest.json'):
        raise ValueError('Uploaded manifest differs from the reviewed local bundle')
    manifest=json.loads(remote_manifest.read_text(encoding='utf-8'))
    wanted=set(manifest['files'])|{'export-manifest.json'}
    remote_files=set(api.list_repo_files(args.repo_id,revision=args.revision))
    extra=remote_files-wanted
    if wanted-remote_files or extra-{'.gitattributes'}:
        raise ValueError('Unexpected or missing files on Hub')
    snapshot=Path(snapshot_download(args.repo_id,revision=args.revision,cache_dir=cache))
    materialized=args.out/'model';materialized.mkdir(mode=0o700)
    for name in wanted:
        path=Path(name)
        if path.is_absolute() or '..' in path.parts:raise ValueError('Unsafe model member')
        target=materialized/path;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(snapshot/path,target)
    verification=verify_bundle(materialized)
    if ModelCard.load(str(materialized/'README.md')).data.license!='mit':
        raise ValueError('Unexpected card license')
    png=(materialized/'telltale.png').read_bytes()
    import struct
    if struct.unpack('>II',png[16:24])!=(240,64):raise ValueError('Unexpected wordmark dimensions')

    text=synthetic_inputs()[1]
    source=args.out/'synthetic-input.txt';source.write_text(text,encoding='utf-8')
    env=os.environ.copy()
    for key in ('HF_TOKEN','HUGGING_FACE_HUB_TOKEN','HF_TOKEN_PATH'):env.pop(key,None)
    env.update(HF_HOME=str(args.out/'offline-home'),HF_HUB_CACHE=str(args.out/'offline-hub'),
               HF_MODULES_CACHE=str(args.out/'offline-modules'),HF_HUB_OFFLINE='1',
               TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
               PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(materialized))
    process=subprocess.run([sys.executable,str(materialized/'predict.py'),'--model-dir',str(materialized),
                            '--input',str(source)],cwd=args.out,env=env,capture_output=True,text=True,check=True)
    result=json.loads(process.stdout)['results'][manifest['model_id']]
    expected=json.loads((materialized/'parity.json').read_text(encoding='utf-8'))['synthetic_cases'][1]
    if result['status']!='scored' or result['canonical_words']!=200:
        raise ValueError('Downloaded model did not score the synthetic passage')
    if result['flagged']!=expected['flagged'] or result['document_score']!=expected['document_score']:
        raise ValueError('Downloaded model score differs from original same-geometry reference')
    if result['probability_ai'] is not None or result['threshold']!=.999836535297546:
        raise ValueError('Inference policy changed')
    verify_bundle(materialized)
    receipt=dict(repo_id=args.repo_id,revision=args.revision,private_verified=True,
        anonymous_api_status=anonymous_status,manifest_sha256=digest(remote_manifest),
        file_checks=verification,weights_sha256=manifest['files']['model.safetensors']['sha256'],
        server_added_metadata={name:digest(snapshot/name) for name in sorted(extra)},
        card_license='mit',wordmark_pixels=[240,64],downloaded_revision_loaded_offline=True,
        inference=dict(synthetic_words=200,status=result['status'],document_score=result['document_score'],
                       flagged=result['flagged'],cutoff=result['threshold'],probability_ai=None,
                       matches_original_reference=True),
        model_accuracy_not_reassessed=True,private_corpus_used=False,credentials_in_child=False,
        elapsed_seconds=round(time.monotonic()-started,3))
    (args.out/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':main()
