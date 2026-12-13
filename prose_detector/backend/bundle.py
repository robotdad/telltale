"""Load the downloaded standalone runtime after checking its payload hashes."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types


def verify_download(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory/'export-manifest.json').read_text(encoding='utf-8'))
    expected = manifest['files']
    for name, record in expected.items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe bundle manifest path')
        path = directory/relative
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(directory):
            raise ValueError('Missing or unsafe bundle file: '+name)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(8*1024*1024), b''):
                digest.update(block)
        if path.stat().st_size != record['bytes'] or digest.hexdigest() != record['sha256']:
            raise ValueError('Bundle file integrity failure: '+name)
    required = {'telltale.json', 'telltale_runtime/__init__.py', 'model.safetensors'}
    if not required.issubset(expected):
        raise ValueError('Not a complete Telltale inference bundle')
    for path in directory.rglob('*'):
        relative = path.relative_to(directory)
        if relative.parts[:2] == ('.cache','huggingface') or '__pycache__' in relative.parts:
            continue
        if path.is_file() and relative.as_posix() not in set(expected)|{'export-manifest.json','.gitattributes'}:
            raise ValueError('Unexpected bundle file: '+relative.as_posix())
    return directory


def load_download(directory):
    directory = verify_download(directory)
    existing = sys.modules.get('telltale_runtime')
    if existing and Path(existing.__file__).resolve().parent != directory/'telltale_runtime':
        raise ValueError('Another model runtime is already imported; start a fresh process')
    sys.path.insert(0,str(directory))
    runtime = importlib.import_module('telltale_runtime')
    return runtime.load_detector(directory)


def load_downloads(directories, *, catalog=None):
    """Serve published bundles together; each imports its own reviewed adapter."""
    from .registry import Registry
    from .service import DetectorBackend
    catalog=catalog or json.loads(Path(__file__).with_name('releases.json').read_text(encoding='utf-8'))
    specs=[]
    for index,path in enumerate(directories):
        directory=verify_download(path)
        settings=json.loads((directory/'telltale.json').read_text(encoding='utf-8'))
        manifest=json.loads((directory/'export-manifest.json').read_text(encoding='utf-8'))
        manifest_sha=hashlib.sha256((directory/'export-manifest.json').read_bytes()).hexdigest()
        release=next((r for r in catalog['models'] if r['model_id']==settings['model_id']),None)
        if release is None or release['manifest_sha256']!=manifest_sha:
            raise ValueError('Bundle is not the pinned published release')
        if settings['source_checkpoint_sha256']!=release['source_checkpoint_sha256'] or settings['cutoff']!=release['cutoff']:
            raise ValueError('Published version or cutoff mismatch')
        alias='_telltale_published_'+manifest_sha
        if alias not in sys.modules:
            package=types.ModuleType(alias)
            package.__file__=str(directory/'telltale_runtime/__init__.py')
            package.__path__=[str(directory/'telltale_runtime')]
            sys.modules[alias]=package
        adapter=importlib.import_module(alias+'.adapter')
        adapter_hash=hashlib.sha256(Path(adapter.__file__).read_bytes()).hexdigest()
        specs.append(dict(id=settings['model_id'],backbone=settings['base_model'],revision=settings['base_revision'],
            run=settings['run'],adapter=alias+'.adapter:HubTokenAdapter',adapter_sha256=adapter_hash,
            model_directory=str(directory),batch_size=settings['batch_size'],device='cuda',cutoff=settings['cutoff'],
            output_type='token_evidence',input_policy=settings['input_policy'],train_words=200,
            checkpoint_sha256=settings['source_checkpoint_sha256'],release_version=release['version'],
            display_name='Telltale '+release['version'],default=index==0,hub_id=release['hub_id'],
            hub_revision=release['revision'],artifact_manifest_sha256=manifest_sha,
            weights_sha256=manifest['files']['model.safetensors']['sha256'],
            config_sha256=manifest['files']['config.json']['sha256'],
            tokenizer_sha256=manifest['files']['tokenizer.json']['sha256']))
    return DetectorBackend(Registry(dict(schema_version=1,models=specs)),cache=None)
