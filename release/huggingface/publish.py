"""Verify/plan by default. An explicit flag stages a new PRIVATE model on the Hub."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def verify(root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from prose_detector.provenance.publication_privacy import assert_public
    assert_public(root, model_card=True)
    manifest = json.loads((root / 'export-manifest.json').read_text(encoding='utf-8'))
    if manifest.get('license') != 'mit' or not manifest.get('parity_run'):
        raise ValueError('MIT declaration and completed parity required')
    parity = json.loads((root / 'parity.json').read_text(encoding='utf-8'))
    if parity.get('passed') is not True:
        raise ValueError('Parity did not pass')
    result = []
    for name, expected in manifest['files'].items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe bundle member')
        path = root / relative
        if path.is_symlink() or path.stat().st_size != expected['bytes']:
            raise ValueError('Bundle member changed: ' + name)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(8*1024*1024),b''):digest.update(block)
        if digest.hexdigest() != expected['sha256']:
            raise ValueError('Bundle member hash differs: ' + name)
        result.append(name)
    return sorted(result + ['export-manifest.json'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--repo-id', default='robotdad/telltale-ettin-400m-v1')
    parser.add_argument('--upload-private', action='store_true', help='Creates a NEW private model repo and uploads only manifest-listed files')
    args = parser.parse_args()
    files = verify(args.bundle)
    if not args.upload_private:
        print(json.dumps(dict(action='local_plan_only', repo_id=args.repo_id, files=files,
                              creates_repo=False, uploads=False), indent=2))
        return
    from huggingface_hub import HfApi, CommitOperationAdd
    api = HfApi()
    # Refuse an existing destination instead of overwriting or guessing a retry.
    api.create_repo(args.repo_id, repo_type='model', private=True, exist_ok=False)
    commit = api.create_commit(repo_id=args.repo_id, repo_type='model',
        operations=[CommitOperationAdd(path_in_repo=name, path_or_fileobj=args.bundle/name) for name in files],
        commit_message='Stage verified Telltale Ettin400M v1 model',
        commit_description='MIT; exact tensor and synthetic inference parity; no human text or training corpus.')
    print(json.dumps(dict(repo_id=args.repo_id, private=True, commit=commit.oid), indent=2))


if __name__ == '__main__':
    main()
