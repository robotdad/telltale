"""Conservative storage checks shared by acquisition and model experiments."""
from prose_detector.common.paths import LOCAL_DATA, STUDY_ROOT
import json
from pathlib import Path
import shutil
import os

GIB = 1024 ** 3
STUDY_GIB_CAP = 26
ROOT = STUDY_ROOT


def usage(path):
    total = 0
    pending=[path]
    while pending:
        directory=pending.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(entry.path)
                        elif entry.is_file():
                            # DirEntry reuses Windows enumeration metadata rather
                            # than issuing a separate stat call for every file.
                            total += entry.stat().st_size
                    except FileNotFoundError:
                        pass
        except FileNotFoundError:
            pass  # Package managers atomically move temporary cache files.
    return total


def check(additional=0, category='all'):
    ROOT.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(ROOT).free
    # The ignored project folder is physical storage too, even though legacy
    # artifacts stay in the external study tree. Avoid double-counting nesting.
    private = LOCAL_DATA if ROOT.resolve() == STUDY_ROOT.resolve() and not LOCAL_DATA.resolve().is_relative_to(ROOT.resolve()) else None
    private_bytes = usage(private) if private else 0
    total = usage(ROOT) + private_bytes
    if free - additional < 200 * GIB:
        raise RuntimeError('Would violate 200 GiB free-space reserve')
    if total + additional > STUDY_GIB_CAP * GIB:
        raise RuntimeError(f'Would exceed {STUDY_GIB_CAP} GiB initial-study artifact budget')
    corpus_bytes = usage(ROOT / 'corpus') + (usage(private/'sources') + usage(private/'excerpts') if private else 0)
    if private:
        corpus_bytes += usage(private/'mixed-text-v1/acquisition/sources')
    if category == 'corpus' and corpus_bytes + additional > 2 * GIB:
        raise RuntimeError('Would exceed 2 GiB corpus budget')
    return {'artifact_bytes': total, 'private_project_bytes': private_bytes, 'corpus_bytes': corpus_bytes, 'free_bytes': free, 'root': str(ROOT)}


if __name__ == '__main__':
    print(json.dumps(check(), indent=2))
