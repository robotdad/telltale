"""Stage a self-contained safe-format Telltale model locally; never upload."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys

from prose_detector.common.paths import REPO_ROOT


MODEL_ID = 'encoder-ettin-mixed-v3-c-epoch-1'


def file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(part)
    return digest.hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')


def verify_bundle(root, *, privacy=True):
    root = Path(root)
    if privacy:
        from prose_detector.provenance.publication_privacy import assert_public
        assert_public(root, model_card=True)
    manifest = json.loads((root / 'export-manifest.json').read_text(encoding='utf-8'))
    expected = manifest['files']
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()
              and '__pycache__' not in p.parts and p.name != 'export-manifest.json'}
    if actual != set(expected):
        raise ValueError('Unexpected or missing files in model bundle')
    for name, record in expected.items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe manifest path')
        path = root / relative
        if path.is_symlink() or path.stat().st_size != record['bytes'] or file_sha(path) != record['sha256']:
            raise ValueError('Bundle file changed: ' + name)
    if any(p.endswith(('.pt', '.pth', '.bin', '.sqlite', '.jsonl')) for p in expected):
        raise ValueError('Unexpected checkpoint/cache/corpus format')
    return {'verified': True, 'files': len(expected), 'bytes': sum(r['bytes'] for r in expected.values())}


def refresh_materials(source, out, *, source_commit):
    """Replace presentation only, retaining byte-identical inference and parity."""
    source, out = Path(source).resolve(), Path(out).resolve()
    if out.exists():
        raise FileExistsError('Preserve existing exports')
    if out.is_relative_to(REPO_ROOT) and not out.is_relative_to(REPO_ROOT / 'release-staging'):
        raise ValueError('Model artifacts must stay outside tracked source')
    if not re.fullmatch('[0-9a-f]{40}', source_commit or ''):
        raise ValueError('Expected exact materials source commit')
    # Old presentation may be the leak being repaired. Integrity remains mandatory;
    # privacy is enforced on the refreshed output and on every upload plan.
    verify_bundle(source, privacy=False)
    previous = json.loads((source/'export-manifest.json').read_text(encoding='utf-8'))
    if not previous.get('parity_run') or not json.loads((source/'parity.json').read_text())['passed']:
        raise ValueError('Prior numerical parity must have passed')
    out.mkdir(parents=True, mode=0o700)
    for name in previous['files']:
        target = out/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source/name, target)
    for name in ('README.md','telltale.png','telltale.svg'):
        shutil.copyfile(REPO_ROOT/'release/huggingface'/name, out/name)
    settings = json.loads((out/'telltale.json').read_text())
    if 'proposed_hub_id' in settings:
        settings['hub_id'] = settings.pop('proposed_hub_id')
    write(out/'telltale.json',settings)
    presentation = {'README.md','telltale.png','telltale.svg','telltale.json'}
    retained = {name:record['sha256'] for name,record in previous['files'].items() if name not in presentation}
    if any(file_sha(out/name) != digest for name,digest in retained.items()):
        raise ValueError('Refresh changed inference/weights/tokenizer or numerical evidence')
    files = {p.relative_to(out).as_posix(): {'sha256':file_sha(p),'bytes':p.stat().st_size}
             for p in sorted(out.rglob('*')) if p.is_file()}
    manifest = previous | dict(status='verified_export', materials_source_commit=source_commit,
        presentation_update_only=True, prior_export_manifest_sha256=file_sha(source/'export-manifest.json'),
        retained_inference_file_sha256=retained, numerical_policy_changed=False, files=files)
    write(out/'export-manifest.json',manifest)
    return verify_bundle(out)


def export(registry_path, out, *, parity=False, source_commit=None, model_id=MODEL_ID,
           hub_id='robotdad/telltale-ettin-400m-v1', release_version=None,
           evaluation=None, card=None):
    import torch
    import transformers
    import safetensors
    import huggingface_hub
    from transformers import AutoConfig, AutoTokenizer
    from prose_detector.models.modeling_telltale import TelltaleConfig, TelltaleForTokenClassification

    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError('Preserve prior model export; use a new output directory')
    if out.is_relative_to(REPO_ROOT) and not out.is_relative_to(REPO_ROOT / 'release-staging'):
        raise ValueError('Weights must stay outside tracked source or under release-staging/')
    configuration = json.loads(Path(registry_path).read_text(encoding='utf-8'))
    spec = next(s for s in configuration['models'] if s['id'] == model_id)
    checkpoint = Path(spec['checkpoint'])
    if file_sha(checkpoint) != spec['checkpoint_sha256']:
        raise ValueError('Original checkpoint hash mismatch')
    base = AutoConfig.from_pretrained(spec['backbone'], revision=spec['revision'],
                                      cache_dir=spec['cache_dir'], local_files_only=True)
    values = base.to_dict()
    for name in ('model_type', 'architectures', '_name_or_path', 'auto_map'):
        values.pop(name, None)
    values.update(num_labels=2, id2label={0:'HUMAN', 1:'AI'}, label2id={'HUMAN':0, 'AI':1})
    config = TelltaleConfig(**values)
    config._attn_implementation = 'sdpa'
    config._name_or_path = ''
    config.tie_word_embeddings = False
    model = TelltaleForTokenClassification(config).float().eval()
    state = torch.load(checkpoint, map_location='cpu', weights_only=True)
    model.load_state_dict(state, strict=True)
    parameter_count = sum(p.numel() for p in model.parameters())
    out.mkdir(parents=True, mode=0o700)
    model.save_pretrained(out, safe_serialization=True, max_shard_size='2GB')
    tokenizer = AutoTokenizer.from_pretrained(spec['backbone'], revision=spec['revision'],
                                             cache_dir=spec['cache_dir'], local_files_only=True)
    tokenizer.save_pretrained(out)
    del state, model, tokenizer

    materials = REPO_ROOT / 'release/huggingface'
    for source, target in [('LICENSE', 'LICENSE'),
                           ('release/huggingface/README.md', 'README.md'),
                           ('release/huggingface/predict.py', 'predict.py'),
                           ('release/huggingface/third-party/LICENSE-ETTIN.txt', 'LICENSE-ETTIN.txt'),
                           ('release/huggingface/third-party/ettin-license-source.json', 'ettin-license-source.json'),
                           ('release/huggingface/telltale.svg', 'telltale.svg'),
                           ('release/huggingface/telltale.png', 'telltale.png')]:
        shutil.copyfile(REPO_ROOT / source, out / target)
    shutil.copyfile(card or materials/'README.md',out/'README.md')
    shutil.copyfile(evaluation or REPO_ROOT/'data/experiments/ettin-mixed-v3-c/results/diagnostic-C-primary_prose_zero-metrics.json',out/'evaluation.json')
    runtime = out / 'telltale_runtime'
    runtime.mkdir()
    source_hashes = {}
    for name in ('registry.py', 'service.py', 'scanner.py', 'token_scanner.py', 'document_policy.py'):
        source = REPO_ROOT / 'prose_detector/backend' / name
        value = source.read_bytes()
        if name == 'scanner.py':
            old = b'from prose_detector.models.encoder_input import canonical_text'
            if value.count(old) != 1:
                raise ValueError('Unexpected scanner normalization import')
            value = value.replace(old, b'from .normalization import canonical_text')
        (runtime / name).write_bytes(value)
        source_hashes['prose_detector/backend/' + name] = file_sha(source)
    shutil.copyfile(REPO_ROOT / 'prose_detector/models/encoder_input.py', runtime / 'normalization.py')
    shutil.copyfile(materials / 'runtime_adapter.py', runtime / 'adapter.py')
    shutil.copyfile(materials / 'runtime_init.py', runtime / '__init__.py')
    settings = dict(model_id=model_id, hub_id=hub_id,
                    run=spec['run'], base_model=spec['backbone'], base_revision=spec['revision'],
                    source_checkpoint_sha256=spec['checkpoint_sha256'], cutoff=spec['cutoff'],
                    label_mapping={'0':'HUMAN', '1':'AI'}, input_policy=spec['input_policy'],
                    nominal_window_words=200, batch_size=8, qualified_attention='sdpa',
                    qualified_inference='CUDA autocast BF16 logits, CPU float64 softmax',
                    probability_ai=None, score_is_calibrated=False,
                    normalization='NFKC, collapse whitespace, remove standalone ATX markers',
                    aggregation='mean subword-to-word, mean across covering windows, maximum covered-word document score',
                    source_snapshot_hashes=source_hashes)
    if release_version:
        settings.update(release_version=release_version,display_name='Telltale '+release_version)
    write(out / 'telltale.json', settings)
    environment = dict(python=sys.version.split()[0], torch=str(torch.__version__),
                       transformers=transformers.__version__, safetensors=safetensors.__version__,
                       huggingface_hub=huggingface_hub.__version__, cuda=torch.version.cuda)
    write(out / 'environment.json', environment)
    (out / 'requirements.txt').write_text(
        'torch=='+str(torch.__version__).split('+')[0]+'\ntransformers=='+transformers.__version__+
        '\nsafetensors=='+safetensors.__version__+'\nhuggingface-hub=='+huggingface_hub.__version__+'\n', encoding='utf-8')
    if parity:
        from prose_detector.provenance.verify_hf import verify_parity
        write(out / 'parity.json', verify_parity(out, spec))
    if file_sha(checkpoint) != spec['checkpoint_sha256']:
        raise ValueError('Original checkpoint changed during export')
    if source_commit is None:
        source_commit = subprocess.check_output(['git', '-C', str(REPO_ROOT), 'rev-parse', 'HEAD'], stderr=subprocess.DEVNULL).decode().strip()
    if not re.fullmatch('[0-9a-f]{40}', source_commit):
        raise ValueError('Expected exact source commit')
    files = {p.relative_to(out).as_posix(): {'sha256':file_sha(p), 'bytes':p.stat().st_size}
             for p in sorted(out.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    manifest = dict(format_version=1, status='verified_export' if parity else 'export_complete', model_id=model_id,
                    source_commit=source_commit, source_checkpoint_sha256=spec['checkpoint_sha256'],
                    parameters=parameter_count, weights_dtype='float32', license='mit',
                    upstream_notice='LICENSE-ETTIN.txt', optimizer_or_training_text_included=False,
                    parity_run=parity, files=files)
    write(out / 'export-manifest.json', manifest)
    return verify_bundle(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['export', 'verify', 'refresh'])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--registry', type=Path, default=REPO_ROOT / 'configs/detector_frontend_registry.json')
    parser.add_argument('--parity', action='store_true', help='Run a bounded synthetic-only CUDA round-trip check')
    parser.add_argument('--source-commit', help='Exact commit when executing an archived source snapshot without .git')
    parser.add_argument('--from-bundle',type=Path,help='Verified prior bundle for presentation-only refresh')
    parser.add_argument('--model-id',default=MODEL_ID)
    parser.add_argument('--hub-id',default='robotdad/telltale-ettin-400m-v1')
    parser.add_argument('--release-version')
    parser.add_argument('--evaluation',type=Path)
    parser.add_argument('--card',type=Path)
    args = parser.parse_args()
    if args.action=='refresh':
        if not args.from_bundle:parser.error('--from-bundle required')
        result=refresh_materials(args.from_bundle,args.out,source_commit=args.source_commit)
    else:
        result = verify_bundle(args.out) if args.action == 'verify' else export(args.registry, args.out, parity=args.parity, source_commit=args.source_commit,
            model_id=args.model_id,hub_id=args.hub_id,release_version=args.release_version,evaluation=args.evaluation,card=args.card)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
