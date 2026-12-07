"""Bounded BNC acquisition; preserve original archive and license evidence."""
import hashlib
import json
import urllib.request
import zipfile
from prose_detector.common.storage import ROOT, check

URL = 'https://llds.ling-phil.ox.ac.uk/llds/xmlui/bitstream/handle/20.500.14106/2554/2554.zip?sequence=4&isAllowed=y'
LIMIT = 1300 * 1024**2

def main():
    out = ROOT/'corpus/bnc'
    out.mkdir(exist_ok=True)
    target = out/'2554.zip'
    if target.exists():
        print('Archive already present; refusing overwrite', flush=True)
        return
    check(LIMIT, 'corpus')
    for name, url in [('licence.html', 'https://www.natcorp.ox.ac.uk/docs/licence.html')]:
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read(2*1024**2)
        (out/name).write_bytes(body)
    partial = out/'2554.zip.partial'
    digest = hashlib.sha256()
    count = 0
    with urllib.request.urlopen(URL, timeout=90) as response, partial.open('wb') as stream:
        size = response.headers.get('Content-Length')
        if size and int(size) > LIMIT:
            raise RuntimeError('Archive exceeds reserved download limit')
        while True:
            chunk = response.read(4*1024**2)
            if not chunk:
                break
            if count + len(chunk) > LIMIT:
                raise RuntimeError('Download size limit reached; incomplete archive retained')
            stream.write(chunk)
            digest.update(chunk)
            count += len(chunk)
            if count % (64*1024**2) == 0:
                print(f'Downloaded {count//1024**2} MiB', flush=True)
    with zipfile.ZipFile(partial) as archive:
        inventory = [{'name': i.filename, 'bytes': i.file_size, 'compressed_bytes': i.compress_size} for i in archive.infolist()]
    partial.rename(target)
    (out/'archive-inventory.json').write_text(json.dumps(inventory, indent=2))
    receipt = {'url': URL, 'bytes': count, 'sha256': digest.hexdigest(), 'members': len(inventory),
               'uncompressed_bytes': sum(i['bytes'] for i in inventory), 'extracted': False}
    (out/'download-receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)

if __name__ == '__main__':
    main()
