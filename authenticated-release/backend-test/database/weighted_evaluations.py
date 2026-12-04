"""Append-only evaluation persistence and legacy-run read reconstruction."""
import json
import hashlib
import math
from decimal import Decimal, ROUND_HALF_EVEN

from sqlalchemy import inspect

from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from database.models import (
    WeightedEvaluation, WeightedScenarioEvaluation, WeightedKPIEvaluation,
    SimulationRun, ScenarioResult, CostResult, KPIResult,
)


def _legacy_kpi_precision(value):
    """Reproduce legacy six-decimal KPI ORM precision."""
    if value is None:
        return None
    return float(
        Decimal(str(value)).quantize(
            Decimal("0.000001"),
            rounding=ROUND_HALF_EVEN,
        )
    )


def evidence_frames(db, simulation_run_id):
    """Read only this run's persisted observations, including provisional flags."""
    import pandas as pd

    costs, kpis = [], []
    scenarios = db.query(ScenarioResult).filter_by(simulation_run_id=simulation_run_id).all()
    for scenario in scenarios:
        for cost in db.query(CostResult).filter_by(scenario_result_id=scenario.scenario_result_id).all():
            if cost.cost_code == 'TOTAL_LOGISTICS_COST':
                costs.append(dict(Scenario=scenario.scenario_name, Total_Logistics_Cost=cost.amount,
                    TLC_Status=cost.status, Currency=cost.currency, Provisional_Flag=cost.provisional_flag))
        for kpi in db.query(KPIResult).filter_by(scenario_result_id=scenario.scenario_result_id).all():
            kpis.append(dict(Scenario=scenario.scenario_name, KPI_Code=kpi.kpi_code,
                Value=_legacy_kpi_precision(kpi.value), Status=kpi.status, Unit=kpi.unit))
    return pd.DataFrame(costs), pd.DataFrame(kpis)


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False, default=str).encode()).hexdigest()


def _binding(db, run_id):
    # Column queries avoid stale ORM identity-map objects and preserve the
    # database's actual decimal precision. No source/import rows are changed.
    run_keys=['simulation_run_id','forecast_run_id','workload_hash','simulation_horizon_days','random_seed','status']
    scenario_keys=['scenario_result_id','scenario_name','status','logical_order_count','requested_quantity']
    run=db.query(*[getattr(SimulationRun,k) for k in run_keys]).filter(SimulationRun.simulation_run_id==run_id).one()
    scenarios=db.query(*[getattr(ScenarioResult,k) for k in scenario_keys]).filter(ScenarioResult.simulation_run_id==run_id).order_by(ScenarioResult.scenario_result_id).all()
    result={'run':dict(zip(run_keys,run)), 'scenarios':[], 'costs':[], 'kpis':[]}
    for scenario in scenarios:
        result['scenarios'].append(dict(zip(scenario_keys,scenario)))
        for model,key in [(CostResult,'costs'),(KPIResult,'kpis')]:
            columns=list(model.__table__.columns)
            rows=db.query(*columns).filter(model.scenario_result_id==scenario.scenario_result_id).order_by(columns[0]).all()
            result[key].extend([dict(zip([column.name for column in columns],row)) for row in rows])
    return _hash(result)


def _pair_blockers(db, run_id):
    run=db.query(SimulationRun).filter_by(simulation_run_id=run_id).one()
    rows=db.query(ScenarioResult).filter_by(simulation_run_id=run_id).all()
    blockers=[]
    if run.status!='READY' or not run.workload_hash or len(run.workload_hash)!=64 or any(c not in '0123456789abcdef' for c in run.workload_hash):
        blockers.append('Completed run and exact simulation workload SHA-256 are required.')
    if run.simulation_horizon_days is None or not math.isfinite(float(run.simulation_horizon_days)) or run.simulation_horizon_days<=0:
        blockers.append('A finite positive shared simulation period is required.')
    if len(rows)!=2 or {r.scenario_name for r in rows}!={'CENTRALIZED','DECENTRALIZED'} or any(r.status!='READY' for r in rows):
        blockers.append('Exactly two completed distribution scenarios from the same run are required.')
    elif any(r.requested_quantity is None or not math.isfinite(float(r.requested_quantity)) or r.requested_quantity<0 for r in rows) or rows[0].requested_quantity!=rows[1].requested_quantity:
        blockers.append('Comparable finite scenario demand quantities are required.')
    elif rows[0].logical_order_count!=rows[1].logical_order_count:
        blockers.append('Supplied logical-order counts must agree; unknown counts are never inferred from split event rows.')
    return blockers


def _withheld(evaluation, reasons):
    from copy import deepcopy
    result=deepcopy(evaluation);result['evaluation_status']='NOT_READY'
    result['evaluation_blockers']=list(dict.fromkeys(result.get('evaluation_blockers',[])+reasons))
    for key in ['centralized_score','decentralized_score','score_difference']:result[key]=None
    for scenario in result['scenarios']:
        scenario['evaluation_status']='NOT_READY';scenario['overall_score']=None
        for item in scenario['items']:
            item.update(normalized_score=None,weighted_contribution=None,evaluation_item_status='NOT_READY')
    return result


def persist_evaluation(db, simulation_run_id, evaluation):
    # READY scores are computed from the persisted values (PHP cents / KPI
    # decimals), rather than assuming an unrounded upstream float survived SQL.
    if evaluation.get('cost_evidence_scope','STRICT_OPERATIONAL')!='STRICT_OPERATIONAL':
        raise ValueError('Conditional estimates cannot be persisted as strict operational evaluation.')
    if _hash(evaluation['scoring_rule'])!=evaluation['scoring_rule_sha256']:
        raise ValueError('Scoring rule checksum does not match its content.')
    if evaluation['evaluation_status']=='READY':
        blockers=_pair_blockers(db,simulation_run_id)
        costs,kpis=evidence_frames(db,simulation_run_id)
        evaluation=build_weighted_evaluation(costs,kpis,scoring_rule=evaluation['scoring_rule'])
        if blockers or evaluation['evaluation_status']!='READY':
            raise ValueError('Cannot persist READY evaluation without comparable complete saved evidence: '+ '; '.join(blockers+evaluation['evaluation_blockers']))
    evaluation=dict(evaluation,simulation_evidence_binding=_binding(db,simulation_run_id))
    evaluation['evaluation_payload_sha256']=_hash(evaluation)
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
    # Reuse the session's read-only transaction. Inspecting the Engine checks
    # out a second connection and deadlocks concurrent readers in a small pool.
    if inspect(db.connection()).has_table('weighted_evaluations'):
        stored = db.query(WeightedEvaluation).filter(WeightedEvaluation.simulation_run_id == simulation_run_id).order_by(WeightedEvaluation.evaluation_id.desc()).first()
        if stored is not None:
            try:
                result=json.loads(stored.result_json)
                if result.get('evaluation_payload_sha256') and _hash({k:v for k,v in result.items() if k!='evaluation_payload_sha256'})!=result['evaluation_payload_sha256']:
                    raise ValueError('Saved evaluation payload checksum changed.')
                if _hash(result['scoring_rule'])!=stored.scoring_rule_sha256 or json.loads(stored.rule_json)!=result['scoring_rule']:
                    raise ValueError('Saved scoring-rule evidence changed.')
                if result['evaluation_status']=='READY':
                    reasons=_pair_blockers(db,simulation_run_id)
                    if not result.get('simulation_evidence_binding') or result['simulation_evidence_binding']!=_binding(db,simulation_run_id):
                        reasons.append('Saved evaluation no longer matches this run, workload, cost or KPI evidence.')
                    costs,kpis=evidence_frames(db,simulation_run_id)
                    checked=build_weighted_evaluation(costs,kpis,scoring_rule=result['scoring_rule'])
                    if any(result.get(k)!=v for k,v in checked.items()):
                        reasons.append('Saved weighted scores do not reproduce from current evidence.')
                    if reasons:result=_withheld(result,reasons)
            except (ValueError,KeyError,TypeError,AttributeError):
                costs,kpis=evidence_frames(db,simulation_run_id)
                result=_withheld(build_weighted_evaluation(costs,kpis),['Saved evaluation integrity validation failed.'])
            return {**result, 'evidence_origin':'STORED_EVALUATION', 'evaluation_id':stored.evaluation_id, 'created_at':stored.created_at.isoformat() if stored.created_at else None}
    costs,kpis=evidence_frames(db,simulation_run_id)
    import pandas as pd

    evaluation = build_weighted_evaluation(pd.DataFrame(costs), pd.DataFrame(kpis))
    return {**evaluation,'evidence_origin':'READ_ONLY_LEGACY_RECONSTRUCTION','evaluation_id':None,'created_at':None}


def ensure_evaluation_schema(connection):
    """Add only new tables inside the caller's guarded import transaction."""
    for model in [WeightedEvaluation, WeightedScenarioEvaluation, WeightedKPIEvaluation]:
        model.__table__.create(connection, checkfirst=True)
