"""Build a new, allowlisted source tree from one commit, without Git history.

Site substitutions are supplied privately. Neither their values nor omitted file
names are written into the release. This command never creates a remote or uploads.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

from prose_detector.common.paths import REPO_ROOT
from prose_detector.provenance.publication_privacy import assert_public
from prose_detector.provenance.release_audit import text_fields


def matches(name, pattern):
    expression = re.escape(pattern).replace(r'\*\*/', '(?:.*/)?').replace(r'\*', '[^/]*')
    return re.fullmatch(expression, name) is not None


def build(root, out, policy_path, substitutions_path=None, rules_path=None):
    root, out = Path(root), Path(out)
    if not out.resolve().is_relative_to((root / 'release-staging').resolve()):
        raise ValueError('Source trees must be staged under release-staging/')
    if out.exists():
        raise FileExistsError('Refusing to overwrite an existing source tree')
    policy = json.loads(Path(policy_path).read_text(encoding='utf-8'))
    replacements = json.loads(Path(substitutions_path).read_text(encoding='utf-8')) if substitutions_path else []
    commit = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    archive = subprocess.check_output(['git', '-C', str(root), '-c', 'core.autocrlf=false', 'archive', '--format=tar', commit])
    entries = []
    out.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        for member in stream.getmembers():
            name = member.name
            if not member.isfile() or not any(matches(name, p) for p in policy['include']):
                continue
            if any(matches(name, p) for p in policy.get('exclude', [])):
                continue
            target = out / name
            if not target.resolve().is_relative_to(out.resolve()):
                raise ValueError('Unsafe archive member')
            original = stream.extractfile(member).read()
            body = original
            if target.suffix not in {'.png', '.svg', '.ico'} and not name.startswith('datasets/generated/briefs/'):
                value = original.decode('utf-8')
                for before, after in replacements:
                    value = value.replace(before, after)
                body = value.encode('utf-8')
            if target.suffix in {'.json', '.jsonl'} and name.startswith('data/'):
                rows = [json.loads(x) for x in body.decode().splitlines() if x.strip()] if target.suffix == '.jsonl' else [json.loads(body)]
                if any(list(text_fields(row)) for row in rows):
                    raise ValueError('Possible source-bearing metadata requires separate review: ' + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            entries.append(dict(path=name, bytes=len(body), original_sha256=hashlib.sha256(original).hexdigest(),
                                sha256=hashlib.sha256(body).hexdigest(), publication_view=body != original))
    # Bind publication-view metadata to publication-view bytes. Preserve original
    # scientific digests alongside the new distribution digest, never overwrite
    # them without an explicit sidecar field and manifest entry.
    for filename, field, dependency in policy.get('publication_hash_links', []):
        target = out / filename
        value = json.loads(target.read_text(encoding='utf-8'))
        digest = hashlib.sha256((out / dependency).read_bytes()).hexdigest()
        if value[field] != digest:
            value['original_' + field] = value[field]
            value[field] = digest
            value['publication_view'] = True
            body = (json.dumps(value, indent=2) + '\n').encode('utf-8')
            target.write_bytes(body)
            entry = next(e for e in entries if e['path'] == filename)
            entry.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), publication_view=True)
    # Historical citations can name intentionally omitted operational evidence.
    # Keep their labels as plain text instead of publishing broken relative links.
    omitted_links = 0
    for entry in entries:
        target = out / entry['path']
        if target.suffix != '.md' or entry['path'].startswith('datasets/generated/briefs/'):
            continue
        def reference(match):
            nonlocal omitted_links
            label, location = match.groups()
            if '://' in location or location.startswith(('#', 'mailto:')):
                return match.group(0)
            destination = target.parent / location.split('#')[0]
            if destination.exists():
                return match.group(0)
            omitted_links += 1
            return label + ' (retained study record; outside this distribution)'
        content = re.sub(r'(?<!!)\[([^\]]+)\]\(([^)]+)\)', reference, target.read_bytes().decode('utf-8'))
        body = content.encode('utf-8')
        target.write_bytes(body)
        entry.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                     publication_view=hashlib.sha256(body).hexdigest() != entry['original_sha256'])
    manifest = dict(schema_version=1, source_commit=commit, history_included=False,
                    human_text_included=False, synthetic_responses_included=False,
                    site_paths='Generic /local/telltale paths are operator-configured examples, not qualified deployment profiles.',
                    frozen_evidence='Original hashes are retained. Modified files are explicitly marked publication views, not original byte-identical receipts.',
                    omitted_historical_links_rendered_as_plain_citations=omitted_links,
                    files=entries)
    assert_public(out, rules_path=rules_path)
    # A failed candidate must not carry the manifest consumed by upload workflows.
    (out / 'SOURCE-MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return dict(source_commit=commit, files=len(entries)+1, bytes=sum(e['bytes'] for e in entries), privacy_passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--policy', type=Path, default=REPO_ROOT/'release/source-policy.json')
    parser.add_argument('--substitutions', type=Path)
    parser.add_argument('--private-rules', type=Path)
    args = parser.parse_args()
    print(json.dumps(build(REPO_ROOT, args.out, args.policy, args.substitutions, args.private_rules)))


if __name__ == '__main__':
    main()
