"""Project locations; existing media runtimes and artifacts stay in place."""
import os
from pathlib import Path
import sys

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(os.environ.get('PROSE_DETECTOR_PROJECT_ROOT', PACKAGE_ROOT.parent)).resolve()
CONFIG_DIR = REPO_ROOT / 'configs'
if not CONFIG_DIR.is_dir():
    CONFIG_DIR = Path(sys.prefix) / 'share/prose-detector/configs'
LOCAL_DATA = REPO_ROOT / 'local-data'
legacy_study = REPO_ROOT.parent.parent / 'projects/literary-harness/initial-study'
STUDY_ROOT = Path(os.environ.get('PROSE_DETECTOR_STUDY_ROOT', legacy_study if legacy_study.is_dir() else LOCAL_DATA / 'study')).resolve()


def source_path(name):
    """Locate a unique implementation file for source-hash receipts."""
    if Path(name).name != name:
        raise ValueError('Expected an implementation filename, not a path')
    matches = list(PACKAGE_ROOT.rglob(name))
    if len(matches) != 1:
        raise ValueError(f'Implementation is not unique: {name}')
    return matches[0]


def private_config(name):
    """Source-bearing correction payloads never come from public metadata."""
    if Path(name).name != name:
        raise ValueError('Expected a configuration filename')
    path = LOCAL_DATA / 'configs' / name
    if not path.is_file():
        raise FileNotFoundError(f'Private configuration required: {path}')
    return path
