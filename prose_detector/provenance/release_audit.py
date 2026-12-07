"""Inventory a committed snapshot for review; never equate tracked with publishable."""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

from prose_detector.common.paths import REPO_ROOT


TEXT_KEYS = {'text', 'prompt', 'content', 'body', 'quote', 'quotation', 'snippet', 'before', 'after', 'evidence_text', 'source_text', 'human_text', 'output_text'}
SECRET = re.compile(rb'(?:sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}|hf_[A-Za-z0-9]{25,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----)')


def text_fields(value, pointer=''):
    if isinstance(value, dict):
        for key, item in value.items():
            path = pointer + '/' + key
            if key.lower() in TEXT_KEYS and isinstance(item, str) and len(item) > 160:
                yield {'pointer': path, 'characters': len(item)}
            yield from text_fields(item, path)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from text_fields(item, pointer + '/' + str(i))


def category(name):
    if name.startswith(('docs/history/', 'data/history/', 'scripts/windows/')):
        return 'historical_or_machine_operations'
    if name.endswith('.md') and name not in {'README.md', 'docs/REPRODUCING.md', 'docs/RELEASE-REVIEW.md'}:
        return 'report_or_note_hold_for_clean_public_copy'
    if name.startswith(('data/', 'configs/')):
        return 'study_metadata_review_required'
    return 'source_tests_or_packaging_review_required'


def audit(root, revision='HEAD'):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(root), *args])
    commit = git('rev-parse', '--verify', revision + '^{commit}').decode().strip()
    archive = git('-c', 'core.autocrlf=false', 'archive', '--format=tar', commit)
    entries = []
    groups = defaultdict(list)
    locators = Counter()
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        for member in stream.getmembers():
            if not member.isfile():
                continue
            body = stream.extractfile(member).read()
            name = member.name
            digest = hashlib.sha256(body).hexdigest()
            groups[digest].append(name)
            findings = []
            if SECRET.search(body):
                findings.append({'kind': 'credential_pattern_requires_review'})
            if name.endswith(('.json', '.jsonl')):
                try:
                    records = [json.loads(line) for line in body.decode('utf-8').splitlines() if line.strip()] if name.endswith('.jsonl') else [json.loads(body)]
                    for i, record in enumerate(records):
                        fields = list(text_fields(record))
                        if fields:
                            findings.append({'kind': 'possible_source_bearing_fields', 'row_1based': i + 1, 'fields': fields})
                        if name == 'data/collections/fixed-human-1000-v1/human-index.jsonl':
                            locators[record['locator']['kind']] += 1
                except (UnicodeError, ValueError):
                    findings.append({'kind': 'metadata_parse_failed'})
            entries.append({'path': name, 'bytes': len(body), 'sha256': digest, 'category': category(name), 'findings': findings})
    return {'schema': 1, 'commit': commit, 'scope': 'Committed tree only; no private text or working-tree data read. This is triage, not publication approval.',
            'files': len(entries), 'bytes': sum(e['bytes'] for e in entries),
            'categories': dict(Counter(e['category'] for e in entries)),
            'working_tree_status': git('status', '--porcelain').decode('utf-8').splitlines(),
            'fixed_human_locator_counts': dict(locators),
            'duplicate_content': [names for names in groups.values() if len(names) > 1],
            'entries': entries, 'publication_authorized': False,
            'limitations': ['Markdown/code may contain quotations; require separate review or clean replacements.',
                            'Not an exhaustive secret or copyright scan; renamed/nested source fields can escape heuristic detection.',
                            'Local Git history is not approved. Prepare a reviewed clean tree, not a mirror of this repository.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='HEAD')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to((REPO_ROOT / 'release-staging').resolve()):
        parser.error('--out must be under ignored release-staging/')
    result = audit(REPO_ROOT, args.revision)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k: result[k] for k in ('commit', 'files', 'bytes', 'categories', 'fixed_human_locator_counts')}, indent=2))


if __name__ == '__main__':
    main()
