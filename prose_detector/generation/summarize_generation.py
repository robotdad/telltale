"""Describe collected samples without scoring or training a detector."""
from prose_detector.common.paths import CONFIG_DIR
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median
from prose_detector.generation.generate_claude_corpus import FOLDER, briefs_available
from prose_detector.common.prose_view import prose_view


def main():
    briefs=briefs_available()
    report={'briefs':len(briefs),'source_genres':dict(Counter(r['genre'] for r in briefs.values())),
        'source_issue_flags':sum(bool(r.get('source_issue')) for r in briefs.values()),
        'training_started':False,'content_review':'pending; record validity is not writing-quality approval',
        'models':{}}
    report['response_adjudications']=json.loads((CONFIG_DIR / 'generation_adjudications.json').read_text(encoding='utf-8'))
    matched=set(briefs)
    duplicates=defaultdict(list)
    for family in ('sol','terra','luna','opus','sonnet','haiku'):
        paths=(FOLDER/'openai'/family).glob('long-*.json') if family in ('sol','terra','luna') else (FOLDER/'claude'/family).glob('*/sample.json')
        lengths=[]; comparison_lengths=[]; headings=0; short=[]; transports=Counter(); tool_calls=[]; comparison_ids=set()
        for path in sorted(paths):
            row=json.loads(path.read_text(encoding='utf-8-sig'))
            if report['response_adjudications'].get(f"{family}:{row['id']}",{}).get('include_in_comparison') is not False:
                comparison_ids.add(row['id'])
            text,removed=prose_view(row['text']); length=len(text.split())
            lengths.append(length);headings+=bool(removed)
            if row['id'] in comparison_ids:comparison_lengths.append(length)
            if length<500:short.append({'id':row['id'],'words':length})
            if row.get('tool_item_types'):tool_calls.append(row['id'])
            transports[row.get('generation_transport','chat-agent' if family in ('sol','terra','luna') else 'claude-cli')]+=1
            duplicates[hashlib.sha256(text.encode()).hexdigest()].append({'family':family,'id':row['id']})
        report['models'][family]={'saved':len(lengths),'prose_words':{'min':min(comparison_lengths),'median':median(comparison_lengths),'max':max(comparison_lengths)} if comparison_lengths else None,
            'explicit_headings_removed':headings,'under_500_words_for_review':short,
            'tool_use_for_review':tool_calls,'generation_transports':dict(transports),
            'comparison_candidates':len(comparison_ids),'missing_or_excluded_ids':sorted(set(briefs)-comparison_ids)}
        refused=len(list((FOLDER/'claude'/family).glob('*/refusal.json')))
        report['models'][family].update(provider_refusals=refused,remaining=len(briefs)-len(lengths)-refused)
        matched &= comparison_ids
    report['total_saved_responses']=sum(r['saved'] for r in report['models'].values())
    report['total_prose_candidates']=sum(r['comparison_candidates'] for r in report['models'].values())
    report['total_provider_refusals']=sum(r['provider_refusals'] for r in report['models'].values())
    report['collection_finished']=all(r['remaining']==0 for r in report['models'].values())
    report['fully_matched_source_candidates']=len(matched)
    report['fully_matched_source_ids']=sorted(matched)
    report['exact_prose_duplicates']=[group for group in duplicates.values() if len(group)>1]
    (FOLDER/'collection-summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    lines=['# Six-model collection status','',
        'All samples remain pending content review. No detector training has started.','',
        '| Model | Saved responses | Prose candidates | Refusals | Candidate words: min / median / max | Heading removal |',
        '| --- | ---: | ---: | ---: | --- | ---: |']
    for family,r in report['models'].items():
        w=r['prose_words']
        lengths=f"{w['min']} / {w['median']:g} / {w['max']}" if w else '—'
        lines.append(f"| {family} | {r['saved']} | {r['comparison_candidates']} | {r['provider_refusals']} | {lengths} | {r['explicit_headings_removed']} |")
    lines += ['',f"Source briefs: {len(briefs)}. Sources with context/extraction flags: {report['source_issue_flags']}.",
        f"Sources with comparison candidates from all six models: {len(matched)} (content review still pending).",
        f"Exact duplicate prose groups: {len(report['exact_prose_duplicates'])}.",
        'Lengths below 500 words and any tool use are listed for review in collection-summary.json; they are not silently regenerated.',
        'CLI and earlier chat-agent samples retain separate generation provenance. Raw outputs are preserved.']
    (FOLDER/'collection-summary.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({f:r['saved'] for f,r in report['models'].items()}))


if __name__=='__main__':main()
