#!/usr/bin/env python3
"""Build the model-facing payload from the case-local inputs."""
from __future__ import annotations



def model_payload(case: dict) -> dict:
    features = case['feature_columns']
    return {
        'case_id':case['case_id'], 'forecast_setting':case['forecast_setting'],
        'track':'semantic' if case['view']=='with_descriptions' else 'numeric_only',
        'horizon_months':1, 'feature_columns':features,
        'factor_cards':[{'factor_id':f['id'],'neutral_name':f['name']} for f in case['feature_descriptions']],
        'metadata':{'id_column':'id','time_column':'time_key','seed':1,
                    'forecast_horizon_months':1,'future_labels_included':False,
                    'train_months':case['train_months'],'validation_months':case['validation_months']},
        'predict':{'schema':['id','time_key',*features],'label_included':False},
    }
