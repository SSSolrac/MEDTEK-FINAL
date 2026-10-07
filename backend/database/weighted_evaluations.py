"""Append-only evaluation persistence and legacy-run read reconstruction."""
import json

import pandas as pd
from sqlalchemy import inspect

from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from database.models import (
    WeightedEvaluation, WeightedScenarioEvaluation, WeightedKPIEvaluation,
    ScenarioResult, CostResult, KPIResult,
)


def persist_evaluation(db, simulation_run_id, evaluation):
    # Caller owns the transaction, alongside cost/KPI/recommendation persistence.
    existing = db.query(WeightedEvaluation).filter(WeightedEvaluation.scoring_rule_version == evaluation['scoring_rule_version']).all()
    if any(row.scoring_rule_sha256 != evaluation['scoring_rule_sha256'] for row in existing):
        raise ValueError('Scoring rule content changed without a new version; existing evaluation provenance is immutable.')
    record = WeightedEvaluation(simulation_run_id=simulation_run_id,
        scoring_rule_version=evaluation['scoring_rule_version'], scoring_rule_sha256=evaluation['scoring_rule_sha256'],
        evaluation_status=evaluation['evaluation_status'], centralized_score=evaluation['centralized_score'],
        decentralized_score=evaluation['decentralized_score'], score_difference=evaluation['score_difference'],
        rule_json=json.dumps(evaluation['scoring_rule'], sort_keys=True, allow_nan=False),
        result_json=json.dumps(evaluation, sort_keys=True, allow_nan=False))
    db.add(record); db.flush()
    for scenario in evaluation['scenarios']:
        stored = WeightedScenarioEvaluation(evaluation_id=record.evaluation_id, scenario=scenario['scenario'],
            evaluation_status=scenario['evaluation_status'], overall_score=scenario['overall_score'])
        db.add(stored); db.flush()
        for item in scenario['items']:
            db.add(WeightedKPIEvaluation(scenario_evaluation_id=stored.scenario_evaluation_id,
                kpi_code=item['kpi_code'], raw_value=item['raw_value'], raw_status=item['raw_status'],
                weight=item['weight'], direction=item['direction'], normalization_status=item['normalization_status'],
                normalization_method=item['normalization_method'], normalization_parameters_json=json.dumps(item['normalization_parameters']),
                normalized_score=item['normalized_score'], weighted_contribution=item['weighted_contribution'],
                benchmark_status=item['benchmark_status'], benchmark_json=json.dumps(item['benchmark']), blocker=item['blocker'],
                provenance_json=json.dumps({key:item.get(key) for key in ['provenance','normalization_provenance','benchmark_provenance','evidence_source','notes']})))
    return record


def read_evaluation(db, simulation_run_id):
    # Legacy production has no evaluation schema. Do not create/backfill it on GET.
    if inspect(db.get_bind()).has_table('weighted_evaluations'):
        stored = db.query(WeightedEvaluation).filter(WeightedEvaluation.simulation_run_id == simulation_run_id).order_by(WeightedEvaluation.evaluation_id.desc()).first()
        if stored is not None:
            return {**json.loads(stored.result_json), 'evidence_origin':'STORED_EVALUATION', 'evaluation_id':stored.evaluation_id, 'created_at':stored.created_at.isoformat() if stored.created_at else None}
    costs, kpis = [], []
    scenarios = db.query(ScenarioResult).filter(ScenarioResult.simulation_run_id == simulation_run_id).all()
    for scenario in scenarios:
        strict = db.query(CostResult).filter(CostResult.scenario_result_id == scenario.scenario_result_id,
                                             CostResult.cost_code == 'TOTAL_LOGISTICS_COST').all()
        for cost in strict:
            costs.append({'Scenario':scenario.scenario_name, 'Total_Logistics_Cost':cost.amount, 'TLC_Status':cost.status, 'Currency':cost.currency})
        for kpi in db.query(KPIResult).filter(KPIResult.scenario_result_id == scenario.scenario_result_id).all():
            kpis.append({'Scenario':scenario.scenario_name, 'KPI_Code':kpi.kpi_code, 'Value':kpi.value,'Status':kpi.status,'Unit':kpi.unit})
    evaluation = build_weighted_evaluation(pd.DataFrame(costs), pd.DataFrame(kpis))
    return {**evaluation,'evidence_origin':'READ_ONLY_LEGACY_RECONSTRUCTION','evaluation_id':None,'created_at':None}


def ensure_evaluation_schema(connection):
    """Add only new tables inside the caller's guarded import transaction."""
    for model in [WeightedEvaluation, WeightedScenarioEvaluation, WeightedKPIEvaluation]:
        model.__table__.create(connection, checkfirst=True)
