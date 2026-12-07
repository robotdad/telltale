"""Pure loss weighting, boundary metrics and prospective C epoch selection."""
from bisect import bisect_left
import math

from prose_detector.training.mixed_ab_common import binary_metrics


def row_token_weights(row):
    return [row['token_loss_weight_by_origin'].get(str(label),0.) if label!=-100 else 0. for label in row['token_labels']]


def boundary_metrics(row,highlights,doc,tolerance=20):
    empty=dict(true_boundaries=0,predicted_boundaries=0,true_boundaries_found=0,predicted_boundaries_matched=0,boundary_distance_sum_words=0,boundaries_with_prediction=0)
    if row['kind']!='mixed':return empty
    starts=[w['start'] for w in doc['words']];length=len(row['text'])
    truth=sorted({bisect_left(starts,p) for s in row['spans'] if s['origin']=='ai' for p in [s['start'],s['end']] if 0<p<length})
    predicted=sorted({bisect_left(starts,p) for h in highlights for p in [h['start'],h['end']] if 0<p<length})
    distances=[min(abs(t-p) for p in predicted) for t in truth] if predicted else []
    reverse=[min(abs(t-p) for t in truth) for p in predicted] if truth else []
    return dict(true_boundaries=len(truth),predicted_boundaries=len(predicted),true_boundaries_found=sum(d<=tolerance for d in distances),predicted_boundaries_matched=sum(d<=tolerance for d in reverse),boundary_distance_sum_words=sum(distances),boundaries_with_prediction=len(distances))


def localization_metrics(rows):
    result=binary_metrics(rows);tp=result['highlighted_ai_characters'];fp=result['highlighted_human_characters'];total=result['ai_characters']
    precision=tp/(tp+fp) if tp+fp else 0;recall=tp/total if total else 0
    result['ai_character_f05']=1.25*precision*recall/(.25*precision+recall) if precision+recall else 0
    for name in ['true_boundaries','predicted_boundaries','true_boundaries_found','predicted_boundaries_matched','boundary_distance_sum_words','boundaries_with_prediction']:result[name]=sum(r.get(name,0) for r in rows)
    result['boundary_recall_20_words']=result['true_boundaries_found']/result['true_boundaries'] if result['true_boundaries'] else None
    result['boundary_precision_20_words']=result['predicted_boundaries_matched']/result['predicted_boundaries'] if result['predicted_boundaries'] else None
    result['conditional_boundary_mae_words']=result['boundary_distance_sum_words']/result['boundaries_with_prediction'] if result['boundaries_with_prediction'] else None
    return result


def epoch_decision(rows,epoch,cutoff,baseline_spill):
    primary=[r for r in rows if r['genre']!='poetry' and r.get('selection_eligible',True)]
    human=localization_metrics([r for r in primary if r['kind']=='human']);mixed=localization_metrics([r for r in primary if r['kind']=='mixed'])
    by_genre={g:localization_metrics([r for r in primary if r['kind']=='mixed' and r['genre']==g]) for g in sorted({r['genre'] for r in primary if r['kind']=='mixed'})}
    macro=sum(m['ai_character_f05'] for m in by_genre.values())/len(by_genre) if by_genre else 0
    spill=mixed['human_character_false_highlight_fraction'] or 0
    eligible=cutoff<=1 and human['human_documents']>0 and human['human_false_flags']==0 and spill<=baseline_spill+1e-12 and mixed['highlighted_ai_characters']>0
    return dict(epoch=epoch,cutoff=cutoff,eligible=eligible,human=human,mixed=mixed,primary_macro_character_f05=macro,primary_by_genre=by_genre,poetry=localization_metrics([r for r in rows if r['genre']=='poetry']),baseline_human_character_spill=baseline_spill,primary_genres_exclude_poetry=True)


def decision_key(decision):
    return (int(decision['eligible']),decision['primary_macro_character_f05'],-(decision['mixed']['human_character_false_highlight_fraction'] or 0),-decision['epoch'])
