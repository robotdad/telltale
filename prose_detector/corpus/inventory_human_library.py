"""Read-only human-library metadata inventory. Does not approve or split data.

Counts source documents separately from structural units. Periods describe
metadata evidence, not independent verification of first composition dates.
Historical Gutenberg genre tags are discovery proxies and may overlap.
"""
import argparse
import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def years(values):
    return sorted({int(y) for v in values for y in re.findall(r'(?<!\d)(?:1[5-9]\d{2}|20\d{2})(?!\d)', str(v))})


def period(ys):
    def band(y):
        if y < 1945:
            return 'pre1945'
        if y < 1970:
            return '1945-1969'
        if y < 2000:
            return '1970-1999'
        if y < 2022:
            return '2000-2021'
        return '2022+'
    bs = {band(y) for y in ys}
    if len(bs) == 1:
        return next(iter(bs))
    if bs and bs.issubset({'1945-1969', '1970-1999', '2000-2021'}):
        return 'postwar_multiple_subperiods'
    return 'mixed_periods' if bs else 'unknown'


def bnc_genre(row):
    classes = row['classifications']
    if not row['written']:
        return 'spoken_excluded'
    if 'W fict prose' in classes:
        return 'fiction'
    if 'W fict poetry' in classes:
        return 'poetry'
    if any(x.startswith('W letters') or x == 'W email' for x in classes):
        return 'correspondence'
    if any(x.startswith('W newsp') for x in classes):
        return 'journalism'
    if 'W biography' in classes:
        return 'biography_memoir_candidate'
    if any(x.startswith('W essay') for x in classes):
        return 'student_essay'
    if any(x.startswith(('W ac:', 'W nonAc:')) or x in ('W instructional', 'W religion', 'W pop lore') for x in classes):
        return 'expository_candidate'
    return 'other_written'


def historical_tags(row):
    s = (row.get('subjects', '') + '; ' + row.get('title', '')).lower()
    tags = []
    if re.search(r'poetry|poems|sonnets|ballads|verse', s):
        tags.append('poetry')
    if re.search(r'correspondence|\bletters\b', s):
        tags.append('correspondence')
    if re.search(r'periodicals|newspapers|journalism|reportage|\bpunch\b|atlantic monthly', s):
        tags.append('periodical_reportage_candidate')
    if re.search(r'\bessays\b|memoir|autobiograph|biograph|diar(y|ies)', s):
        tags.append('essays_memoir_candidate')
    if re.search(r'fiction|stories|novel|romances', s):
        tags.append('fiction')
    return tags or ['other_or_unclassified']


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--study', type=Path, required=True)
    ap.add_argument('--historical', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    b = args.study
    rows, units, inputs = [], [], []
    def provenance(path):
        inputs.append({'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    bp = b / 'corpus/bnc/document-inventory.jsonl'
    provenance(bp)
    br = jsonl(bp)
    with zipfile.ZipFile(b / 'corpus/bnc/2554.zip') as z:
        for r in br:
            genre = bnc_genre(r)
            ys = years([d.get('value') or d.get('text') for d in r['date_evidence']])
            basis = 'bibliographic edition dates'
            if not ys:
                ys = years([d.get('date') for d in r['creation']])
                basis = 'creation metadata'
            x = {'source': 'BNC', 'id': r['document_id'], 'title': '; '.join(r['titles']), 'authors': r['authors'], 'genre': genre, 'years': ys, 'period': period(ys), 'date_basis': basis, 'local': True, 'training_ready': False}
            if genre in ('poetry', 'correspondence'):
                root = ET.fromstring(z.read(r['archive_member']))
                text = root.find('wtext')
                x['word_tokens'] = len(list(text.iter('w')))
                x['line_elements'] = len(list(text.iter('l')))
                for i, div in enumerate(text.iter('div')):
                    nested = any(v.tag == 'div' for v in list(div.iter())[1:])
                    if nested:
                        continue
                    nw = len(list(div.iter('w')))
                    nl = len(list(div.iter('l')))
                    if not nw or (genre == 'poetry' and not nl):
                        continue
                    head = div.find('head')
                    title = ' '.join(''.join(head.itertext()).split()) if head is not None else ''
                    units.append({'source': 'BNC', 'document_id': r['document_id'], 'genre': genre, 'structural_index': i, 'title': title, 'word_tokens': nw, 'line_elements': nl, 'years': ys, 'period': period(ys), 'authors': r['authors'], 'gap_elements': len(list(div.iter('gap'))), 'unit_status': 'structural candidate; poem/letter boundaries and attribution require review'})
            rows.append(x)
    op = b / 'corpus/oanc/metadata-inventory.jsonl'
    provenance(op)
    for r in jsonl(op):
        path = r['archive_member']
        if '/spoken/' in path:
            genre = 'spoken_excluded'
        elif '/fiction/' in path:
            genre = 'fiction'
        elif '/icic/' in path.lower():
            genre = 'correspondence'
        elif '/journal/' in path:
            genre = 'journalism_or_periodical_candidate'
        elif '/non-fiction/' in path:
            genre = 'nonfiction_candidate'
        elif '/travel_guides/' in path:
            genre = 'travel_expository'
        elif '/technical/' in path:
            genre = 'technical_expository'
        else:
            genre = 'other_written'
        ys = r.get('publication_years_asserted', [])
        rows.append({'source': 'OANC', 'id': r['document_id'], 'title': '; '.join(r.get('titles', [])), 'authors': r.get('authors', []), 'genre': genre, 'years': ys, 'period': period(ys), 'date_basis': 'distributed metadata; includes corpus release dates, not necessarily original publication', 'date_strings': r.get('publication_dates', []), 'collection': '/'.join(path.split('/')[2:5]), 'local': True, 'training_ready': False})
    pp = b / 'corpus/pdr-historical/source-review.jsonl'
    provenance(pp)
    for r in jsonl(pp):
        date_tokens = [token for v in r.get('date_evidence', []) for token in re.findall(r'(?:19|20)\d{2}[-/]\d{2}[-/]\d{2}', v['html'])]
        ys = years(date_tokens)
        rows.append({'source': 'PDR', 'id': r['source_url'], 'title': r['historical_title'], 'genre': 'essays_memoir_candidate', 'years': ys, 'period': period(ys), 'date_basis': 'article metadata; capture date is separate', 'source_sampling_accepted': r['accepted_for_prose_sampling'], 'local': True, 'training_ready': False})
    ep = b / 'corpus/expansion-v1/screened-manifest.json'
    provenance(ep)
    for r in json.loads(ep.read_text(encoding='utf-8')):
        if r.get('status') != 'acquired_pending_review':
            continue
        ys = [int(y) for y in r.get('source_note_years', [])]
        if r['source'] == 'author_hosted':
            ys = [2008]
        rows.append({'source': r['source'], 'id': r['id'], 'title': r.get('title', ''), 'genre': r.get('genre_candidate', 'unknown'), 'years': ys, 'period': period(ys), 'date_basis': 'source note; author page for Doctorow', 'excluded': r['source'] == 'internet_archive', 'local': True, 'training_ready': False})
    hp = args.historical / 'raw/gutenberg/metadata.csv'
    provenance(hp)
    existing = {x.stem for x in (args.historical / 'raw/gutenberg/en').glob('*.txt')}
    with hp.open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            if r['id'] not in existing:
                continue
            tags = historical_tags(r)
            try:
                death = int(r['death_year'])
            except ValueError:
                death = None
            rows.append({'source': 'historical_gutenberg', 'id': r['id'], 'title': r['title'], 'authors': r['authors'], 'genre': 'catalog_proxy_multi_label', 'genre_tags': tags, 'period': 'pre1945_inferred_author_cutoff' if death and death < 1915 else 'unknown', 'author_death_year': death, 'date_basis': 'collector author cutoff, NOT verified original or translation date', 'local': True, 'training_ready': False, 'raw_path': str(args.historical / 'raw/gutenberg/en' / (r['id'] + '.txt'))})
    summary = {'training_started': False, 'count_unit': 'source documents, except structural_units which are unapproved divisions', 'period_caveat': 'BNC dates are edition/creation metadata. Historical author death is not original/translation publication verification. Mixed and unknown are not assigned to postwar.', 'rows_by_source': dict(Counter(r['source'] for r in rows)), 'source_genre_period': [{'source': s, 'genre': g, 'period': p, 'documents': n} for (s,g,p),n in sorted(Counter((r['source'],r['genre'],r['period']) for r in rows).items())], 'historical_overlapping_tags': dict(Counter(g for r in rows if r['source']=='historical_gutenberg' for g in r['genre_tags'])), 'bnc_structural_units': [{'genre': g, 'period': p, 'units': n} for (g,p),n in sorted(Counter((r['genre'],r['period']) for r in units).items())], 'inputs': inputs}
    for name, data in [('local-documents.jsonl', rows), ('bnc-poetry-correspondence-units.jsonl', units)]:
        (args.out / name).write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in data), encoding='utf-8')
    (args.out / 'inventory-summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='inputs'}, indent=2))


if __name__ == '__main__':
    main()
