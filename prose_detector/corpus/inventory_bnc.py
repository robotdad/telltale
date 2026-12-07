"""Inventory BNC XML without expanding its multi-gigabyte annotations."""
from collections import Counter
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
import struct
import zlib
import sys
from prose_detector.common.storage import ROOT, check

def content(node):
    return ' '.join(''.join(node.itertext()).split()) if node is not None else ''

def inspect(raw, member):
    end = raw.index(b'</teiHeader>') + len(b'</teiHeader>')
    root = ET.fromstring(raw[:end] + b'</bncDoc>')
    written = b'<wtext' in raw[end:end+1000]
    source = root.find('teiHeader/fileDesc/sourceDesc')
    if source is None:
        source = ET.Element('sourceDesc')
    return {'document_id': 'bnc:' + root.get('{http://www.w3.org/XML/1998/namespace}id', member),
        'archive_member': member, 'raw_sha256': hashlib.sha256(raw).hexdigest(),
        'written': written,
        'titles': [content(n) for n in source.findall('.//title')],
        'authors': [{'name': content(n), 'id': n.get('n')} for n in source.findall('.//author')],
        'publishers': [content(n) for n in source.findall('.//publisher')],
        'date_evidence': [{'text': content(n), 'value': n.get('value')} for n in source.findall('.//date')],
        'creation': [dict(n.attrib, text=content(n)) for n in root.findall('teiHeader/profileDesc/creation')],
        'classifications': [content(n) for n in root.findall('teiHeader/profileDesc/textClass/classCode')],
        'categories': [n.get('targets') for n in root.findall('teiHeader/profileDesc/textClass/catRef')],
        'rights_notice': content(root.find('teiHeader/fileDesc/publicationStmt/availability')),
        'audit_status': 'pending', 'label': None, 'split': None}

def partial_members(path):
    """Inspect only complete CRC-verified ZIP members; never salvage cut-off XML."""
    with path.open('rb') as stream:
        while True:
            header = stream.read(30)
            if len(header) < 30 or header[:4] != b'PK\x03\x04':
                return
            values = struct.unpack('<4s5H3I2H', header)
            _, version, flags, method, _, _, crc, compressed, expanded, namesize, extra = values
            if flags & 8 or compressed == 0xffffffff or expanded > 100*1024**2:
                raise RuntimeError('Unsupported streaming ZIP member; wait for final archive')
            name = stream.read(namesize).decode('utf-8')
            stream.read(extra)
            data = stream.read(compressed)
            if len(data) != compressed:
                return
            if '/Texts/' not in name or not name.endswith('.xml'):
                continue
            if method == 8:
                data = zlib.decompress(data, -15)
            elif method != 0:
                raise RuntimeError('Unsupported ZIP compression')
            assert len(data) == expanded and zlib.crc32(data) == crc
            yield name, data

def main():
    check(20*1024**2, 'corpus')
    folder = ROOT/'corpus/bnc'
    rows = []
    partial = '--partial' in sys.argv
    if partial:
        rows = [inspect(raw, name) for name, raw in partial_members(folder/'2554.zip.partial')]
    else:
        with zipfile.ZipFile(folder/'2554.zip') as archive:
            for item in archive.infolist():
                if '/Texts/' not in item.filename or not item.filename.endswith('.xml'):
                    continue
                rows.append(inspect(archive.read(item), item.filename))
                if len(rows) % 500 == 0:
                    print(f'Inventoried {len(rows)} documents', flush=True)
    prefix = 'partial-' if partial else ''
    (folder/(prefix+'document-inventory.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))
    summary = {'documents': len(rows), 'written': sum(r['written'] for r in rows),
        'written_with_named_authors': sum(r['written'] and bool(r['authors']) for r in rows),
        'written_classes': dict(Counter(c for r in rows if r['written'] for c in r['classifications'])),
        'training_ready': False, 'expanded_archive': False, 'archive_complete': not partial}
    (folder/(prefix+'inventory-summary.json')).write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

if __name__ == '__main__':
    main()
