"""Bounded OANC acquisition. Inventory is quarantined until document audit."""
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile
from datetime import datetime, timezone
from prose_detector.common.storage import ROOT, check

URL = 'https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/OANC-1.0.1-UTF8.zip'
MAX_ARCHIVE = 450 * 1024 ** 2
MAX_EXTRACT = 300 * 1024 ** 2


def acquire():
    folder = ROOT / 'corpus/oanc'
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / 'OANC-1.0.1-UTF8.zip'
    receipt = folder / 'acquisition.json'
    if archive.exists():
        if not receipt.exists():
            raise RuntimeError('Existing archive lacks receipt; refusing unverified reuse')
        expected = json.loads(receipt.read_text())['sha256']
        if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Existing archive checksum mismatch')
        return archive
    check(MAX_ARCHIVE, 'corpus')
    partial = archive.with_suffix('.partial')
    if partial.exists():
        raise RuntimeError('Partial download exists; inspect before retrying')
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(URL, timeout=60) as response, partial.open('xb') as out:
        advertised = int(response.headers.get('Content-Length', 0))
        if advertised > MAX_ARCHIVE:
            raise RuntimeError('Archive exceeds per-download cap')
        while chunk := response.read(1024 ** 2):
            size += len(chunk)
            if size > MAX_ARCHIVE:
                raise RuntimeError('Streaming download exceeded cap')
            if size % (32 * 1024 ** 2) == 0:
                check(len(chunk), 'corpus')
            out.write(chunk)
            digest.update(chunk)
    with zipfile.ZipFile(partial) as z:
        if not z.infolist():
            raise RuntimeError('Empty archive')
    partial.rename(archive)
    receipt.write_text(json.dumps({'url': URL, 'bytes': size, 'sha256': digest.hexdigest(),
        'acquired_utc': datetime.now(timezone.utc).isoformat(),
        'terms_url': 'https://anc.org/data/oanc/download/',
        'terms_note': 'Official page permits research and development including commercial development; preserve supplied terms and source attribution.'}, indent=2), encoding='utf-8')
    return archive


def inventory(archive):
    folder = archive.parent
    out = folder / 'text-and-metadata'
    records = []
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        (folder / 'archive-inventory.json').write_text(json.dumps([
            {'name': e.filename, 'bytes': e.file_size, 'compressed_bytes': e.compress_size}
            for e in entries], indent=2), encoding='utf-8')
        selected = [e for e in entries if not e.is_dir() and
                    (Path(e.filename).suffix.lower() in {'.txt', '.anc'} or
                     Path(e.filename).name.lower() in {'publicationstmt.xml', 'respstmt.xml'} or
                     any(w in Path(e.filename).name.lower() for w in ('readme', 'license', 'licence', 'copying')))]
        projected = sum(e.file_size for e in selected)
        if projected > MAX_EXTRACT:
            raise RuntimeError('Selected extraction exceeds 300 MiB cap')
        check(projected, 'corpus')
        for e in selected:
            target = (out / e.filename).resolve()
            if not target.is_relative_to(out.resolve()):
                raise RuntimeError('Unsafe archive path')
            if e.file_size > 20 * 1024 ** 2:
                raise RuntimeError('Unexpected oversized text/metadata file')
            data = z.read(e)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.read_bytes() != data:
                raise RuntimeError('Existing original differs from archive')
            if not target.exists():
                target.write_bytes(data)
            if target.suffix.lower() == '.txt':
                records.append({'document_id': 'oanc:' + e.filename, 'source': 'OANC',
                    'archive_member': e.filename, 'raw_path': str(target), 'bytes': len(data),
                    'raw_sha256': hashlib.sha256(data).hexdigest(),
                    'metadata_path': str(target.with_suffix('.anc')),
                    'audit_status': 'pending', 'split': None, 'label': None,
                    'publication_year': None, 'author': None,
                    'cleaning': 'none; exact distributed bytes'})
    manifest = folder / 'document-inventory.jsonl'
    manifest.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
    print(json.dumps({'documents_pending_audit': len(records), 'extracted_bytes': projected,
                      'manifest': str(manifest), 'storage': check()}, indent=2))


if __name__ == '__main__':
    inventory(acquire())
