"""Load the downloaded standalone runtime after checking its payload hashes."""
import hashlib
import importlib
import json
from pathlib import Path
import sys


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
