"""Fail closed on infrastructure/credential leaks in a publication tree.

Private host-name deny rules live outside Git and outside the release bundle.
Reports contain category, relative path and line, never the matched content.
"""
import argparse
import json
import os
from pathlib import Path
import re


PATTERNS = {
    'personal_home_path': re.compile(r'/(?:home|Users)/[A-Za-z_][A-Za-z0-9_.-]*(?:/|\b)|(?<![A-Za-z0-9_])[A-Za-z]:[\\/][^\s\"\x27<>]+', re.I),
    'private_network_domain': re.compile(r'\b[\w.-]+\.(?:ts\.net|home\.lan)\b', re.I),
    'private_network_address': re.compile(r'\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})\b|\bfd[0-9a-f]{2}:', re.I),
    'credential_literal': re.compile(r'\b(?:hf_[A-Za-z0-9]{25,}|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,})|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----'),
}
TEXT_SUFFIXES = {'.py','.md','.json','.jsonl','.js','.css','.html','.txt','.toml','.yaml','.yml','.sh','.ps1','.cmd','.service','.caddy','.example'}
PROSPECTIVE = re.compile(r'local release candidate|proposed Hub repository|after publication|no published revision|<published commit', re.I)


def private_rules(path=None):
    location = path or os.environ.get('TELLTALE_PUBLICATION_RULES')
    if not location:
        return {}
    value = json.loads(Path(location).read_text(encoding='utf-8'))
    names = value.get('blocked_hostnames', [])
    return {'private_host_name': re.compile(r'\b(?:' + '|'.join(re.escape(n) for n in names) + r')\b', re.I)} if names else {}


def scan(root, *, rules_path=None):
    root = Path(root)
    rules = PATTERNS | private_rules(rules_path)
    findings = []
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            findings.append(dict(path=path.relative_to(root).as_posix(),line=0,category='symlink'))
            continue
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        for category, pattern in rules.items():
            if pattern.search(relative):
                findings.append(dict(path=relative, line=0, category=category))
        if path.name in {'.env','token','hf-publish-token'}:
            findings.append(dict(path=relative, line=0, category='credential_file'))
        # Vocabulary entries are licensed tokenizer data, not infrastructure;
        # random weight bytes and image pixels are not scanned as prose.
        if path.name == 'tokenizer.json' or path.suffix not in TEXT_SUFFIXES and path.name != 'LICENSE':
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeError:
            findings.append(dict(path=relative, line=0, category='undecodable_text'))
            continue
        for category, pattern in rules.items():
            for match in pattern.finditer(text):
                findings.append(dict(path=relative, line=text.count('\n',0,match.start())+1, category=category))
    return findings


def check_model_card(path):
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    if PROSPECTIVE.search(text):
        raise ValueError('Model card contains publication-status scratch text')
    for reference in re.findall(r'!\[[^\]]*\]\(([^)]+)\)', text):
        if '://' not in reference:
            image = path.parent / reference
            if not image.resolve().is_relative_to(path.parent.resolve()) or not image.is_file():
                raise ValueError('Model card image missing or outside bundle')
    return True


def assert_public(root, *, rules_path=None, model_card=False):
    findings = scan(root, rules_path=rules_path)
    if findings:
        first = findings[0]
        raise ValueError('Publication privacy check failed: '+first['category']+' in '+first['path']+':'+str(first['line']))
    if model_card:
        check_model_card(Path(root)/'README.md')
    return {'passed':True, 'matched_private_contents_logged':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--private-rules',type=Path)
    parser.add_argument('--model-card',action='store_true')
    args=parser.parse_args()
    result=assert_public(args.root,rules_path=args.private_rules,model_card=args.model_card)
    print(json.dumps(result))


if __name__=='__main__':main()
