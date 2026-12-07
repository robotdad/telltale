"""Offline supplemental complete-work proposal; never submits generation."""
import json
import math
from pathlib import Path

from prose_detector.common.paths import REPO_ROOT
from prose_detector.review.extraction_capacity import QUOTAS, GENRES
from prose_detector.review.returned_works import now

CAPACITY=REPO_ROOT/'data/review/returned-works-v1/extraction-capacity/summary.json'
OUT=REPO_ROOT/'data/generation-plan/representative-v2/gap-fill-proposal.json'


def round_work_cap(deficit):
    return math.ceil(deficit/10)*10


def build(capacity):
    models=[]
    for model in capacity['models']:
        if model['returned_works'] != 800:
            models.append({'model_key':model['model_key'],'requested_model':model['requested_model'],
                           'status':'await_original_800_results','additional_requests_released':0,
                           'existing_works_returned':model['returned_works'],
                           'reserve_only_if_no_original_long_passages':{g:QUOTAS[g] for g in GENRES[:4]},
                           'reserve_work_cap_not_predicted_need':800})
            continue
        groups=[g for g in capacity['groups'] if g['model_key']==model['model_key'] and g['genre'] in GENRES[:4]]
        deficits={g['genre']:max(0,QUOTAS[g['genre']]-g['view_capacity']['1000']) for g in groups}
        caps={g:round_work_cap(n) for g,n in deficits.items()}
        pilot={g:(min(caps[g],20 if g=='journalism_reportage' else 10) if n else 0) for g,n in deficits.items()}
        models.append({'model_key':model['model_key'],'requested_model':model['requested_model'],
                       'status':'proposed_not_launched','existing_works_returned':800,
                       'long_passage_deficit':deficits,'mathematical_minimum_new_works':sum(math.ceil(n/2) for n in deficits.values()),
                       'new_complete_work_first_pass_caps':caps,'cap_total':sum(caps.values()),
                       'pilot_requests_included_in_caps':pilot,'pilot_total':sum(pilot.values()),
                       'additional_poetry_requests':0,'additional_correspondence_requests':0})
    known=[m for m in models if m['status']=='proposed_not_launched']
    return {'proposal_id':'representative-v2-supplement-01','status':'proposal_only_not_authorized_or_launched',
            'prepared_at':now(),'basis_capacity_snapshot':capacity['audited_at'],
            'human_freeze_manifest_sha256':capacity['human_freeze_manifest_sha256'],
            'humans_remain_frozen':True,'original_800_briefs_per_model_unchanged':True,
            'objective':'Fill long-prose roots to 250 fiction, 250 essay/review/personal, 200 journalism, 100 expository per model; nested shorter views follow. Keep 100 whole poems and 100 whole letters.',
            'planning_yield_long_passages_per_new_work':1,'maximum_passages_per_work':2,
            'count_policy':'Budget one long passage per complete work, round each deficit up to ten works; a second passage reduces calls. These are caps, not guaranteed yields or commitments to spend every call.',
            'known_long_passage_deficit':sum(sum(m['long_passage_deficit'].values()) for m in known),
            'known_mathematical_minimum_new_works':sum(m['mathematical_minimum_new_works'] for m in known),
            'known_first_pass_work_cap':sum(m['cap_total'] for m in known),
            'known_pilot_requests_included_in_cap':sum(m['pilot_total'] for m in known),
            'known_caps_by_genre':{g:sum(m['new_complete_work_first_pass_caps'][g] for m in known) for g in GENRES[:4]},
            'shared_pilot_distinct_briefs':50,
            'shared_bank_distinct_brief_max_known_models':sum(max(m['new_complete_work_first_pass_caps'][g] for m in known) for g in GENRES[:4]),
            'pending_model_reserve_only':sum(m.get('reserve_work_cap_not_predicted_need',0) for m in models),
            'models':models,
            'prompt_rules':{'complete_works_only':True,'word_token_paragraph_count_requested':False,
                            'ai_style_or_human_imitation_steering':False,'single_response':True,
                            'automatic_continuation':False,'automatic_expansion_or_reroll':False,
                            'human_source_reconstruction':False,'local_models':False},
            'journalism_forms_equal_share':['magazine_cover_feature','narrative_reported_feature','in_depth_profile','investigative_reconstruction','reported_issue_explainer'],
            'pilot_protocol':{'journalism_per_model':20,'other_active_genres_per_model':10,
                              'bulk_release_proposed_threshold_mean_long_passages_per_work':1.0,
                              'if_below_threshold':'Hold bulk calls in that cell and report measured yield; do not automatically burn the remaining cap or demand longer rerolls.',
                              'review':'Jev category/form annotations, deterministic length capacity; fidelity secondary, no general-purpose bulk text review.'},
            'bulk_protocol':{'requests_per_model_genre_tranche_max':50,'stop_each_cell':'Stop issuing new work when its long-root target is met or first-pass cap is spent.',
                             'if_cap_insufficient':'Report residual deficit and actual yield; no automatic spending beyond this proposal.'},
            'comparison_policy':'Version a shared supplemental brief bank and use the same stratified brief prefixes across models receiving that form. Preserve original 800/model as a separate initial commissioning condition; supplemental condition and parent groups remain explicit.',
            'no_supplement_generation_executed':True}


def main():
    plan=build(json.loads(CAPACITY.read_text(encoding='utf-8')))
    OUT.write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:plan[k] for k in ['known_long_passage_deficit','known_mathematical_minimum_new_works','known_first_pass_work_cap','known_pilot_requests_included_in_cap','known_caps_by_genre','pending_model_reserve_only']}))


if __name__=='__main__':main()
