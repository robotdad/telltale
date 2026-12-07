"""Read canonical Markdown brief documents; compile offline, never call a model."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA


BLOCK = re.compile(r'^```brief\n(.*?)\n```\n\n```prompt\n(.*?)\n```', re.M | re.S)
LENGTH_TARGET = re.compile(r'\b(?:approximately|about|at least|no more than|exactly|between)\s+\d[\d,]*(?:\s*(?:-|to)\s*\d[\d,]*)?\s*(?:words?|tokens?|paragraphs?|sentences?)\b', re.I)
STYLE_STEERING = re.compile(r'\b(?:AI[- ]style|AI[- ]like|human[- ]like|humanize|evade (?:a |the )?detector)\b', re.I)


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def parse_document(text, source):
    """UTF-8/LF canonicalization only; prompt blocks are complete API input text."""
    text = text.replace('\r\n', '\n')
    blocks = BLOCK.findall(text)
    if not blocks or len(blocks) != text.count('```brief\n') or len(blocks) != text.count('```prompt\n'):
        raise ValueError(f'Missing or malformed brief/prompt block in {source}')
    rows = []
    for metadata, prompt in blocks:
        row = json.loads(metadata)
        if row.get('status') not in {'draft', 'approved'}:
            raise ValueError('Brief must explicitly be draft or approved')
        if not prompt.strip() or re.search(r'\{(?:task|target_words|context|constraints|form_instruction)\}', prompt):
            raise ValueError('Prompt is empty or contains unrendered placeholders')
        if LENGTH_TARGET.search(prompt) or STYLE_STEERING.search(prompt):
            raise ValueError('Brief contains a numeric length target or authorship-style steering')
        prompt_hash = digest(prompt)
        if row['status'] == 'approved' and row.get('approved_prompt_sha256') != prompt_hash:
            raise ValueError('Approval must be bound to the exact prompt bytes')
        rows.append({**row, 'prompt': prompt, 'prompt_sha256': prompt_hash,
                     'source_document': str(source), 'source_document_sha256': digest(text),
                     'canonicalization': 'UTF-8; CRLF normalized to LF; prompt block body unchanged'})
    return rows


def load_bank(bank_root=None, *, include_drafts=False, require_complete=False):
    config = json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text(encoding='utf-8'))
    bank_root = Path(bank_root or REPO_ROOT/config['brief_documents_root'])
    planned = {r['assignment_id']: r for r in map(json.loads, (REPO_ROOT/config['assignment_index']).read_text(encoding='utf-8').splitlines())}
    rows = []
    seen = set()
    for path in sorted(bank_root.rglob('batch-*.md')):
        source = path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path)
        for row in parse_document(path.read_bytes().decode('utf-8'), source):
            ident = row['assignment_id']
            if ident in seen:
                raise ValueError('Duplicate assignment ID: '+ident)
            seen.add(ident)
            if ident not in planned:
                raise ValueError('Unknown assignment ID: '+ident)
            for key in ('genre', 'subform', 'split', 'prompt_family'):
                if row[key] != planned[ident][key]:
                    raise ValueError(f'Brief differs from planned {key}: {ident}')
            if not row.get('topic_group') or not row.get('coverage'):
                raise ValueError('Topic grouping and coverage metadata required')
            if row['status'] != 'approved' and not include_drafts:
                raise ValueError('Unapproved draft cannot enter generation input: '+ident)
            rows.append(row)
    if not rows:
        raise ValueError('No authored brief documents found')
    if require_complete and len(rows) != config['approved_brief_count']:
        raise ValueError('The complete brief bank has not been authored')
    groups = {}
    for row in rows:
        group = row['topic_group']
        if group in groups and groups[group] != row['split']:
            raise ValueError('Topic group crosses splits: '+group)
        groups[group] = row['split']
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true', help='Allow drafts for offline review only')
    parser.add_argument('--require-complete', action='store_true')
    parser.add_argument('--out', type=Path, default=LOCAL_DATA/'briefs/representative-v2/compiled.jsonl')
    args = parser.parse_args()
    rows = load_bank(include_drafts=args.preview, require_complete=args.require_complete)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in rows).encode('utf-8'))
    print(json.dumps({'authored_briefs': len(rows), 'approved': sum(r['status']=='approved' for r in rows),
                      'preview_only': args.preview, 'model_calls': 0, 'out': str(args.out)}, indent=2))


if __name__ == '__main__':
    main()
