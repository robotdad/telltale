"""Cheap, explicit document labels derived from existing highlight coordinates."""
import math


def validate_policy(policy):
    if policy is None:
        return None
    if not isinstance(policy, dict) or set(policy) - {'ai_minimum_fraction', 'human_minimum_unhighlighted_fraction'}:
        raise ValueError('Invalid document_policy')
    result = dict(ai_minimum_fraction=.8, human_minimum_unhighlighted_fraction=.9)
    result.update(policy)
    for value in result.values():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError('Document fractions must be finite numbers between zero and one')
    if result['ai_minimum_fraction'] + result['human_minimum_unhighlighted_fraction'] <= 1:
        raise ValueError('Human and AI document-label regions must not overlap')
    return result


def merged(intervals):
    result = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def classify_fraction(highlighted, total, policy, complete=True):
    policy = validate_policy(policy)
    if total <= 0 or not complete or policy is None:
        return None
    # Compare counts, avoiding subtraction roundoff at the inclusive boundaries.
    if highlighted >= policy['ai_minimum_fraction'] * total:
        return 'AI'
    if total - highlighted >= policy['human_minimum_unhighlighted_fraction'] * total:
        return 'Human'
    return 'Mixed'


def summarize_document(doc, result, policy=None):
    policy = validate_policy(policy)
    covered = merged((w['start'], w['end']) for w in result['windows'])
    highlights = merged((h['start'], h['end']) for h in result['highlights'])
    total = sum(b-a for a,b in covered)
    highlighted = sum(max(0, min(b,d)-max(a,c)) for a,b in covered for c,d in highlights)
    # Leading/trailing whitespace is outside the analyzed envelope. Internal
    # whitespace is counted, matching the visible highlight spans.
    available = doc['words'][-1]['end']-doc['words'][0]['start'] if doc['words'] else 0
    complete = bool(total and total == available and result['scored_words'] == len(doc['words']))
    return dict(
        label=classify_fraction(highlighted,total,policy,complete), policy=policy,
        any_ai_evidence=result['flagged'], highlighted_characters=highlighted,
        analyzed_characters=total, analyzable_characters=available,
        analyzed_character_fraction=total/available if available else 0,
        ai_highlight_fraction=highlighted/total if total else None,
        unhighlighted_fraction=(total-highlighted)/total if total else None,
        complete=complete, basis='original_unicode_characters_in_union_of_scored_windows',
        interpretation='Coverage-based label only; unhighlighted text is not established human and fractions are not authorship probabilities')
