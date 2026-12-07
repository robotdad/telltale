"""Offline reconstruction and reviewed AI-only exports. Never uploads anything."""
import argparse
import hashlib
import json
from pathlib import Path
import csv
import html
import io
import re
import zipfile
import xml.etree.ElementTree as ET

from prose_detector.common.paths import LOCAL_DATA


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def unique(records, key):
    result = {r[key]: r for r in records}
    if len(result) != len(records):
        raise ValueError('Duplicate ' + key)
    return result


def private_output(path):
    if not Path(path).resolve().is_relative_to(LOCAL_DATA.resolve()):
        raise ValueError('Reconstructed human/mixed text must stay under local-data/')


def write(path, records):
    path = Path(path)
    if path.exists():
        raise FileExistsError('Preserve existing output')
    path.parent.mkdir(parents=True, exist_ok=True)
    # All records are validated before opening the output.
    payload = ''.join(json.dumps(r, ensure_ascii=False, allow_nan=False) + '\n' for r in records)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(payload)
    return {'records': len(records), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def slice_checked(text, offsets, digest):
    a, b = offsets
    if not isinstance(a, int) or not isinstance(b, int) or not 0 <= a < b <= len(text):
        raise ValueError('Invalid code-point coordinates')
    part = text[a:b]
    if sha(part) != digest:
        raise ValueError('Slice hash mismatch')
    return part


def reconstruct_anchors(index, source_map):
    """Mixed-human v1.1: map document IDs to locally saved decoded source files."""
    result = []
    unique(index, 'unit_id')
    for record in index:
        text = Path(source_map[record['document_id']]).read_bytes().decode('utf-8')
        if sha(text) != record['decoded_text_sha256']:
            raise ValueError('Decoded source hash mismatch: ' + record['document_id'])
        parts = {}
        for name in ('before', 'anchor', 'after'):
            a, b = record['offsets'][name]
            if not 0 <= a <= b <= len(text):
                raise ValueError('Invalid anchor coordinates')
            parts['text' if name == 'anchor' else name] = text[a:b]
        if sha(parts['text']) != record['text_sha256']:
            raise ValueError('Anchor hash mismatch: ' + record['unit_id'])
        result.append(record | parts)
    return result


def reconstruct_fixed(index, source_map):
    """Rebuild the original freeze directly from upstream artifacts, not private parents.

    Keys in source_map are source_artifact URIs from the public index. Users
    acquire the licensed originals themselves. Offsets and hashes are immutable.
    """
    from prose_detector.corpus.validate_fixed_collection import Reconstructor
    from prose_detector.corpus.collect_fixed_plan import norm
    unique(index, 'excerpt_id')
    files, tables, archives = {}, {}, {}
    csv_limits = {}
    for row in index:
        if row['locator']['kind'] == 'csv_record_chars':
            uri = row['source_artifact']
            csv_limits[uri] = max(csv_limits.get(uri, 0), row['locator']['record_number_1based'])
    reader = Reconstructor()
    result = []
    try:
        for row in index:
            uri = row['source_artifact']
            path = Path(source_map[uri])
            loc = row['locator']
            kind = loc['kind']
            if kind.startswith('bnc_'):
                if uri not in archives:
                    archives[uri] = zipfile.ZipFile(path)
                raw = archives[uri].read(loc['archive_member'])
            else:
                if uri not in files:
                    files[uri] = path.read_bytes()
                raw = files[uri]
            if hashlib.sha256(raw).hexdigest() != row['source_sha256']:
                raise ValueError('Source hash mismatch: ' + uri)
            if kind.startswith('bnc_'):
                root = ET.fromstring(raw).find('wtext')
                div = list(root.iter('div'))[loc['div_index']] if loc.get('div_index') is not None else root
                if kind == 'bnc_sentences':
                    text = reader.bnc_sentences(div, loc['sentence_ids'])
                elif kind == 'bnc_letter':
                    text = norm(''.join(div.itertext()))
                elif kind == 'bnc_poem':
                    def stanza(node):
                        parts, pending = [], []
                        for child in node:
                            if child.tag == 'l':
                                pending.append(''.join(child.itertext()).strip())
                            elif child.tag == 'lg':
                                if pending:
                                    parts.append('\n'.join(pending)); pending = []
                                part = stanza(child)
                                if part:
                                    parts.append(part)
                        if pending:
                            parts.append('\n'.join(pending))
                        return '\n\n'.join(parts)
                    text = norm(''.join(div.find('head').itertext())) + '\n\n' + stanza(div)
                else:
                    raise ValueError('Unknown BNC locator')
            elif kind == 'decoded_chars':
                text = slice_checked(raw.decode(loc['encoding']), loc['offsets'], row['source_segment_sha256'])
            elif kind == 'html_paragraphs':
                source = raw.decode(loc['encoding'])
                text = ' '.join(norm(html.unescape(re.sub('<[^>]+>', ' ', source[a:b]))) for a, b in loc['html_character_ranges'])
            elif kind == 'csv_record_chars':
                if uri not in tables:
                    csv.field_size_limit(2**24)
                    source = raw.decode('utf-8')
                    # Python3.10's CSV parser rejects NUL, unlike newer Python.
                    # Escape/restore losslessly; do not clean the source text.
                    sentinel = '\U000f0000'
                    if sentinel in source:
                        raise ValueError('CSV escape sentinel collision')
                    csv_reader = csv.DictReader(io.StringIO(source.replace('\x00', sentinel)), strict=True)
                    # Historical snapshots are bounded prefixes. Read every
                    # required complete row; do not parse the unused trailing cut.
                    tables[uri] = [{k: v.replace(sentinel, '\x00') if isinstance(v, str) else v
                                    for k, v in next(csv_reader).items()} for _ in range(csv_limits[uri])]
                record = tables[uri][loc['record_number_1based'] - 1]
                if 'blogger-id:' + record['id'] not in row['authors']:
                    raise ValueError('Blog author differs')
                text = slice_checked(record[loc['field']], loc['offsets'], row['source_segment_sha256'])
            elif kind == 'prior_length_view':
                coords = loc['source_coordinates']
                if row['source_id'] == 'oanc':
                    a, b = coords['parent_variants'][-1]['source_offsets_decoded_chars']
                    parent = norm(raw.decode('utf-8-sig')[a:b])
                elif row['source_id'] == 'pdr':
                    # Citation-repaired paragraphs remove tags without injecting
                    # spaces between inline tags, then unescape/normalize.
                    carrier = ' '.join(norm(html.unescape(re.sub('<[^>]*>', '', raw[a:b].decode('utf-8'))))
                                       for a, b in coords['raw_paragraph_byte_ranges'])
                    a, b = coords['parent_variants'][-1]['segment_text_offsets']
                    parent = carrier[a:b]
                else:
                    raise ValueError('Unknown prior source transformation')
                text = slice_checked(parent, loc['view_offsets'], row['source_segment_sha256'])
                if sha(parent) != loc['parent_text_sha256']:
                    raise ValueError('Rebuilt parent hash differs')
            else:
                raise ValueError('Unsupported locator: ' + kind)
            if sha(text) != row['source_segment_sha256']:
                raise ValueError('Source segment differs: ' + row['excerpt_id'])
            views = [v | {'text': slice_checked(norm(text), v['segment_text_offsets'], v['sha256'])}
                     for v in row['variants']]
            selected = views[-1]['text'] if views else text
            if sha(selected) != row['selected_text_sha256']:
                raise ValueError('Selected text differs: ' + row['excerpt_id'])
            result.append(row | {'text': text, 'selected_text': selected, 'views': views})
    finally:
        for archive in archives.values():
            archive.close()
    return result


def reconstruct_generated(index, parent_map):
    """Selected generated units/views from complete retained parent works."""
    result = []
    unique(index, 'unit_id')
    cache, captures = {}, {}
    for record in index:
        digest = record['parent_sha256']
        if digest not in cache:
            entry = parent_map[digest]
            if isinstance(entry, str):
                cache[digest] = Path(entry).read_bytes().decode('utf-8')
            else:
                # Retained normalized outputs can supply parent works directly;
                # no duplicate text files or raw provider captures are needed.
                key = (entry['path'], entry.get('id_field', 'custom_id'))
                if key not in captures:
                    captures[key] = unique(rows(Path(entry['path'])), key[1])
                cache[digest] = captures[key][entry['id']][entry.get('text_field', 'text')]
            if sha(cache[digest]) != digest:
                raise ValueError('Parent hash mismatch')
        text = slice_checked(cache[digest], record['character_offsets'], record['sha256'])
        views = [v | {'text': slice_checked(text, v['segment_text_offsets'], v['sha256'])}
                 for v in record['views']]
        result.append(record | {'text': text, 'views': views})
    return result


def export_mixed(documents, anchors, reviews):
    """Allowlist benchmark fixtures; publish AI parts and human locators only.

    Reviews bind the complete document hash and exact prompt hash. They attest
    the output has been checked for human copying; no automatic clearance.
    """
    docs = unique(documents, 'id')
    anchors = unique(anchors, 'unit_id')
    unique(reviews, 'id')
    result = []
    for review in reviews:
        row = docs[review['id']]
        if row['kind'] != 'mixed' or row['condition'] not in ('append', 'prepend', 'infill'):
            raise ValueError('Only mixed benchmark fixtures are supported')
        if review.get('output_safe_to_share') is not True or review.get('copying_reviewed') is not True:
            raise ValueError('Publication and copying review required')
        if sha(row['text']) != row['text_sha256'] or review.get('text_sha256') != row['text_sha256']:
            raise ValueError('Review/document hash mismatch')
        prompt_sha = review.get('prompt_sha256', '')
        if len(prompt_sha) != 64 or any(c not in '0123456789abcdef' for c in prompt_sha):
            raise ValueError('Exact saved request prompt hash required')
        anchor = anchors[row['parent_unit_id']]
        from prose_detector.generation.mixed_text import prompt
        if sha(prompt(anchor, row['condition'])) != prompt_sha:
            raise ValueError('Review prompt hash differs from reconstructed exact request')
        # Model identity is the exact recorded requested ID, never a family label.
        model = review['requested_model']
        if not model or model != row['generator']:
            raise ValueError('Requested model differs from fixture generator')
        parts = []
        cursor = 0
        for span in row['spans']:
            a, b = span['start'], span['end']
            if a != cursor or not a < b <= len(row['text']):
                raise ValueError('Spans must cover the complete document in order')
            text = row['text'][a:b]
            digest = sha(text)
            if span.get('sha256', digest) != digest:
                raise ValueError('Span hash mismatch')
            common = {'origin': span['origin'], 'start': a, 'end': b, 'sha256': digest}
            if span['origin'] == 'ai':
                parts.append(common | {'text': text})
            elif span['origin'] == 'separator':
                if text != '\n\n':
                    raise ValueError('Unrecognized separator')
                parts.append(common | {'text': text})
            elif span['origin'] == 'human':
                name = 'before' if row['condition'] == 'infill' and a == 0 else 'after' if row['condition'] == 'infill' else 'anchor'
                if text != anchor['text' if name == 'anchor' else name]:
                    raise ValueError('Human span does not match the referenced anchor part')
                parts.append(common | {'anchor_part': name, 'source_offsets': anchor['offsets'][name]})
            else:
                raise ValueError('Unknown span origin')
            cursor = b
        if cursor != len(row['text']) or not any(p['origin'] == 'ai' for p in parts) or not any(p['origin'] == 'human' for p in parts):
            raise ValueError('Incomplete mixed document')
        result.append({k: row[k] for k in ('id', 'parent_unit_id', 'condition', 'genre', 'split', 'text_sha256')} | {
            'requested_model': model, 'prompt_sha256': prompt_sha,
            'prompt_template': 'prose_detector.generation.mixed_text.prompt',
            'generation_settings': 'See hash-bound saved request; not included in this span export',
            'source_reference': anchor['source_ref'], 'document_id': anchor['document_id'],
            'decoded_text_sha256': anchor['decoded_text_sha256'],
            'coordinate_system': 'Unicode code points; half-open', 'parts': parts,
            'copying_reviewed': True, 'output_safe_to_share': True})
    if not result:
        raise ValueError('No reviewed records selected')
    return result


def reconstruct_mixed(records, anchors):
    anchors = unique(anchors, 'unit_id')
    unique(records, 'id')
    result = []
    for row in records:
        anchor = anchors[row['parent_unit_id']]
        if anchor['decoded_text_sha256'] != row['decoded_text_sha256']:
            raise ValueError('Anchor source identity differs')
        parts = []
        cursor = 0
        for part in row['parts']:
            if part['origin'] == 'human':
                name = part['anchor_part']
                if part['source_offsets'] != anchor['offsets'][name]:
                    raise ValueError('Human source coordinates differ')
                text = anchor['text' if name == 'anchor' else name]
            elif part['origin'] in ('ai', 'separator'):
                text = part['text']
            else:
                raise ValueError('Unknown span origin')
            if sha(text) != part['sha256'] or part['start'] != cursor or part['end'] != cursor + len(text):
                raise ValueError('Part hash/coordinates differ')
            cursor += len(text)
            parts.append(text)
        text = ''.join(parts)
        if sha(text) != row['text_sha256']:
            raise ValueError('Reconstructed document differs')
        result.append(row | {'text': text})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['fixed', 'anchors', 'generated', 'export-mixed', 'mixed'])
    parser.add_argument('--records', type=Path, required=True)
    parser.add_argument('--map', type=Path, help='JSON object: document ID or parent hash -> local file')
    parser.add_argument('--anchors', type=Path)
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.action != 'export-mixed':
        private_output(args.out)
    elif not args.out.resolve().is_relative_to((LOCAL_DATA.parent / 'release-staging').resolve()):
        raise ValueError('Exports must stay under release-staging/')
    records = rows(args.records)
    if args.action in ('fixed', 'anchors', 'generated'):
        if args.map is None:
            parser.error('--map required')
        mapping = json.loads(args.map.read_text(encoding='utf-8'))
        output = {'fixed': reconstruct_fixed, 'anchors': reconstruct_anchors, 'generated': reconstruct_generated}[args.action](records, mapping)
    else:
        if args.anchors is None or args.action == 'export-mixed' and args.reviews is None:
            parser.error('--anchors required; export-mixed also requires --reviews')
        anchors = rows(args.anchors)
        output = export_mixed(records, anchors, rows(args.reviews)) if args.action == 'export-mixed' else reconstruct_mixed(records, anchors)
    print(json.dumps(write(args.out, output), indent=2))


if __name__ == '__main__':
    main()
