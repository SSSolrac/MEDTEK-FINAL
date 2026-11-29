from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
import os
import secrets
import math
from decimal import Decimal, ROUND_HALF_EVEN
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from database.database import get_db
from database.weighted_evaluations import read_evaluation, evidence_frames

from database.models import (
    CostResult,
    ForecastRun,
    KPIResult,
    Recommendation,
    ScenarioResult,
    SimulationRun,
)


router = APIRouter(
    prefix="/api/simulation",
    tags=["Simulation"],
)


_capstone_key = APIKeyHeader(name='X-Capstone-Token', auto_error=False)


def _supported_number(value, unit=None):
    """Unavailable or corrupt saved values remain null on read-only APIs."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    if str(unit).upper() in {'%', 'PERCENT', 'PERCENTAGE'} and number > 100:
        return None
    return number


@router.get('/exploratory-decision')
def get_exploratory_decision():
    """Read-only local proposal; does not run engines or update accepted results."""
    from services.exploratory_tlc import calculate_exploratory, InvalidInput
    from fastapi.responses import JSONResponse
    try:
        result = calculate_exploratory()
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail='Exploratory input package is incomplete or not configured.') from error
    except (InvalidInput, ValueError, KeyError, TypeError, OverflowError) as error:
        raise HTTPException(status_code=422, detail='Exploratory inputs are invalid or frozen evidence changed. Review the versioned input files.') from error
    return JSONResponse(result, headers={'Cache-Control': 'no-store'})


def require_capstone_access(token: str | None = Depends(_capstone_key)):
    """Fail closed when no operator execution credential has been configured."""
    expected = os.environ.get('MEDTEK_CAPSTONE_API_TOKEN', '')
    if not expected:
        raise HTTPException(status_code=503, detail='Capstone execution access is not configured.')
    if token is None or not secrets.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail='Capstone execution access denied.')


@router.get("/runs/{simulation_run_id}/kpis")
def get_simulation_kpis(
    simulation_run_id: int,
    db: Session = Depends(get_db),
):
    simulation_run = (
        db.query(SimulationRun)
        .filter(
            SimulationRun.simulation_run_id
            == simulation_run_id
        )
        .first()
    )

    if simulation_run is None:
        raise HTTPException(
            status_code=404,
            detail="Simulation run not found.",
        )

    scenarios = (
        db.query(ScenarioResult)
        .filter(
            ScenarioResult.simulation_run_id
            == simulation_run_id
        )
        .order_by(
            ScenarioResult.scenario_name
        )
        .all()
    )

    scenario_data = []

    for scenario in scenarios:
        kpis = (
            db.query(KPIResult)
            .filter(
                KPIResult.scenario_result_id
                == scenario.scenario_result_id
            )
            .order_by(
                KPIResult.kpi_code
            )
            .all()
        )

        kpi_data = []

        for kpi in kpis:
            value = _supported_number(kpi.value, kpi.unit)
            if value is not None:
                value = float(
                    Decimal(str(value)).quantize(
                        Decimal("0.000001"),
                        rounding=ROUND_HALF_EVEN,
                    )
                )
            kpi_data.append(
                {
                    "code": kpi.kpi_code,
                    "name": kpi.kpi_name,
                    "value": value,
                    "unit": kpi.unit,
                    "status": 'NOT_READY' if value is None and kpi.status == 'READY' else kpi.status,
                    "calculation_basis":
                        kpi.calculation_basis,
                    "notes": kpi.notes,
                }
            )

        scenario_data.append(
            {
                "scenario_result_id":
                    scenario.scenario_result_id,
                "scenario":
                    scenario.scenario_name,
                "status":
                    scenario.status,
                "kpis":
                    kpi_data,
            }
        )

    return {
        "simulation_run_id":
            simulation_run.simulation_run_id,
        "simulation_status":
            simulation_run.status,
        "scenarios":
            scenario_data,
    }


@router.get("/runs/{simulation_run_id}/costs")
def get_simulation_costs(
    simulation_run_id: int,
    db: Session = Depends(get_db),
):
    simulation_run = (
        db.query(SimulationRun)
        .filter(
            SimulationRun.simulation_run_id
            == simulation_run_id
        )
        .first()
    )

    if simulation_run is None:
        raise HTTPException(
            status_code=404,
            detail="Simulation run not found.",
        )

    scenarios = (
        db.query(ScenarioResult)
        .filter(
            ScenarioResult.simulation_run_id
            == simulation_run_id
        )
        .order_by(
            ScenarioResult.scenario_name
        )
        .all()
    )

    scenario_data = []

    for scenario in scenarios:
        costs = (
            db.query(CostResult)
            .filter(
                CostResult.scenario_result_id
                == scenario.scenario_result_id
            )
            .order_by(
                CostResult.cost_code
            )
            .all()
        )

        cost_data = []

        for cost in costs:
            amount = _supported_number(cost.amount)
            if amount is not None:
                amount = float(
                    Decimal(str(amount)).quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_EVEN,
                    )
                )
            if cost.cost_code == 'TOTAL_LOGISTICS_COST' and cost.provisional_flag:
                amount = None
            cost_data.append(
                {
                    "code": cost.cost_code,
                    "name": cost.cost_name,
                    "amount": amount,
                    "currency": cost.currency,
                    "status": 'NOT_READY' if amount is None and cost.status == 'READY' else cost.status,
                    "provisional":
                        cost.provisional_flag,
                    "cost_basis":
                        cost.cost_basis,
                    "blocker_message":
                        cost.blocker_message,
                    "notes":
                        cost.notes,
                }
            )

        scenario_data.append(
            {
                "scenario_result_id":
                    scenario.scenario_result_id,
                "scenario":
                    scenario.scenario_name,
                "status":
                    scenario.status,
                "costs":
                    cost_data,
            }
        )

    return {
        "simulation_run_id":
            simulation_run.simulation_run_id,
        "simulation_status":
            simulation_run.status,
        "scenarios":
            scenario_data,
    }


@router.get("/runs/{simulation_run_id}/recommendation")
def get_simulation_recommendation(
    simulation_run_id: int,
    db: Session = Depends(get_db),
):
    simulation_run = (
        db.query(SimulationRun)
        .filter(
            SimulationRun.simulation_run_id
            == simulation_run_id
        )
        .first()
    )

    if simulation_run is None:
        raise HTTPException(
            status_code=404,
            detail="Simulation run not found.",
        )

    recommendation = (
        db.query(Recommendation)
        .filter(
            Recommendation.simulation_run_id
            == simulation_run_id
        )
        .order_by(
            Recommendation.recommendation_id.desc()
        )
        .first()
    )

    evaluation = read_evaluation(db, simulation_run_id)
    if recommendation is None and evaluation['evaluation_status'] != 'READY':
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    decision = None
    if evaluation['evaluation_status'] == 'READY':
        from analytics.simulation.recommendation import build_manuscript_recommendation
        costs,kpis=evidence_frames(db,simulation_run_id)
        # Strict complete TLC is also a valid cost comparison. Never use the
        # old diagnostic winner as the final weighted decision.
        costs=costs.assign(Scenario_Comparable_Logistics_Cost=costs.Total_Logistics_Cost,
                           Scenario_Comparable_Status=costs.TLC_Status)
        decision=build_manuscript_recommendation(costs,kpis,evaluation=evaluation)
    final_scenario = decision.recommended_scenario if decision else None
    final_status = decision.status if decision else ('NOT_READY' if recommendation.status=='READY' else recommendation.status)
    summary = decision.recommendation_summary if decision else recommendation.recommendation_summary
    rationale = decision.rationale if decision else recommendation.rationale
    if decision is None and recommendation.recommended_scenario is not None:
        summary='Final Recommendation unavailable: the saved diagnostic winner is not a complete approved weighted evaluation.'
        rationale='; '.join(evaluation['evaluation_blockers'])
    return {
        "simulation_run_id":
            simulation_run_id,

        "status":
            final_status,

        "recommended_scenario":
            final_scenario,

        "cost_winner":
            (getattr(decision, "cost_winner") if decision else recommendation.cost_winner),

        "service_winner":
            (getattr(decision, "service_winner") if decision else recommendation.service_winner),

        "cost_comparison_status":
            (getattr(decision, "cost_comparison_status") if decision else recommendation.cost_comparison_status),

        "service_comparison_status":
            (getattr(decision, "service_comparison_status") if decision else recommendation.service_comparison_status),

        "summary":
            summary,

        "recommendation_summary":
            summary,

        "rationale":
            rationale,
        "evaluation_status": evaluation['evaluation_status'],
        "scoring_rule_version": evaluation['scoring_rule_version'],
        "centralized_score": evaluation['centralized_score'],
        "decentralized_score": evaluation['decentralized_score'],
        "score_difference": evaluation['score_difference'],
        "scoring_blockers": evaluation['evaluation_blockers'],
        "diagnostic_status": recommendation.status if recommendation else None,
        "diagnostic_recommended_scenario": recommendation.recommended_scenario if recommendation else None,
    }
@router.get("/runs/{simulation_run_id}/evaluation")
def get_simulation_evaluation(simulation_run_id: int, db: Session = Depends(get_db)):
    run = db.query(SimulationRun).filter(SimulationRun.simulation_run_id == simulation_run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Simulation run not found.")
    return {"simulation_run_id": simulation_run_id, **read_evaluation(db, simulation_run_id)}


@router.get("/runs/latest")
def get_latest_simulation_run(
    db: Session = Depends(get_db),
):
    simulation_run = (
        db.query(SimulationRun)
        .filter(
            SimulationRun.status == "READY"
        )
        .order_by(
            SimulationRun.simulation_run_id.desc()
        )
        .first()
    )

    if simulation_run is None:
        raise HTTPException(
            status_code=404,
            detail="No completed simulation run found.",
        )

    forecast_run = (
        db.query(ForecastRun)
        .filter(ForecastRun.forecast_run_id == simulation_run.forecast_run_id)
        .first()
    )

    scenarios = (
        db.query(ScenarioResult)
        .filter(
            ScenarioResult.simulation_run_id
            == simulation_run.simulation_run_id
        )
        .order_by(
            ScenarioResult.scenario_name
        )
        .all()
    )

    return {
        "simulation_run_id":
            simulation_run.simulation_run_id,

        "forecast_run_id": simulation_run.forecast_run_id,

        "created_at": simulation_run.created_at,
        "started_at": simulation_run.started_at,
        "completed_at": simulation_run.completed_at,

        "linked_forecast": (
            {
                "forecast_run_id": forecast_run.forecast_run_id,
                "status": forecast_run.status,
                "forecast_start_date": forecast_run.forecast_start_date,
                "forecast_end_date": forecast_run.forecast_end_date,
                "input_dataset_hash": forecast_run.input_dataset_hash,
            }
            if forecast_run is not None
            else None
        ),

        "status":
            simulation_run.status,

        "random_seed":
            simulation_run.random_seed,

        "workload_hash":
            simulation_run.workload_hash,

        "simulation_horizon_days": (
            float(
                simulation_run.simulation_horizon_days
            )
            if simulation_run.simulation_horizon_days
            is not None
            else None
        ),

        "scenarios": [
            {
                "scenario_result_id":
                    scenario.scenario_result_id,

                "scenario":
                    scenario.scenario_name,

                "status":
                    scenario.status,
            }
            for scenario in scenarios
        ],
    }


@router.get('/capstone/readiness')
def get_capstone_readiness():
    """Preparation/status for the client-defined alternative; no simulation."""
    from services.capstone_simulation import capstone_readiness
    from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
    try:
        result = capstone_readiness()
        # This status endpoint needs counts and blockers, not client input rows.
        return {key: value for key, value in result.items() if key not in {
            'Precision_Blockers', 'Supplier_Regional_Time_Reference', 'Stocking_Proxy_Reference'}}
    except DirectHubInputError as error:
        # Public preparation errors identify the check without leaking product,
        # hub or assumption records from confidential frozen input tables.
        report = error.report.copy(deep=True)
        report['Details'] = 'Frozen inputs require correction; inspect the local validation report.'
        raise HTTPException(status_code=422, detail=report.to_dict(orient='records')) from error


class CapstoneEvaluationRequest(BaseModel):
    tables: dict[str, list[dict]]
    random_seed: int = Field(ge=0, strict=True)
    forecast_package_id: str | None = None


@router.post('/capstone/evaluate', dependencies=[Depends(require_capstone_access)])
def evaluate_capstone_inputs(request: CapstoneEvaluationRequest):
    """Explicit in-memory evaluation, independent of historical/production runs."""
    import json
    from services.capstone_simulation import evaluate_capstone
    from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
    from analytics.simulation.engine import SimulationInputError
    try:
        result = evaluate_capstone(request.tables, random_seed=request.random_seed)
    except DirectHubInputError as error:
        raise HTTPException(status_code=422, detail=error.report.to_dict(orient='records')) from error
    except SimulationInputError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except (ValueError, TypeError) as error:
        raise HTTPException(status_code=422, detail='Invalid capstone decision or evidence input.') from error
    from services.capstone_results import CONTRACT_VERSION, scenario_contract, validated_resources, records
    import pandas as pd
    _, blockers = validated_resources(request.tables, result.readiness['Scenario_ID'], pd.DataFrame(request.tables['demand']),
        result.inventory.Availability_Tracked_Days.max(), receiving_hubs=result.inventory.Hub_ID.unique())
    scenario = scenario_contract(result.readiness['Scenario_ID'], result.events, result.inventory,
        result.cost_summary, result.kpi_summary, accounting_status='RECONCILED_ISOLATED_ACCOUNTING_ONLY', blockers=blockers)
    readiness = result.readiness | {'Resource_Utilization_Status': result.kpi_summary.loc[
        result.kpi_summary.KPI.eq('Resource Utilization'), 'Status'].iloc[0],
        'Conditional_TLC_Status': result.cost_summary.iloc[0].Conditional_TLC_Status}
    return dict(Contract_Version=CONTRACT_VERSION, Scenarios=[scenario], Recommendation=scenario['Recommendation'],
        Scenario_ID=result.readiness['Scenario_ID'], Execution_Mode='ISOLATED_IN_MEMORY', Service_Status='SIMULATED',
        Topology_Definition_Status='CLIENT_DEFINED_CAPSTONE_REQUIREMENT',
        Terminal_Policy='EXPLICIT_SUPPLIER_PLAN_WITH_RETAINED_FIFO_BACKORDERS',
        Production_Runner_Registered=False, Readiness=readiness,
        KPI_Results=records(result.kpi_summary),
        Cost_Results=records(result.cost_summary),
        Demand_Requirements=len(result.requirements), Event_Count=len(result.events))


class CapstoneComparisonRequest(CapstoneEvaluationRequest):
    central_random_seed: int = Field(ge=0, strict=True)


@router.post('/capstone/compare', dependencies=[Depends(require_capstone_access)])
def compare_capstone_inputs(request: CapstoneComparisonRequest):
    from services.capstone_simulation import compare_capstone
    from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
    from analytics.simulation.engine import SimulationInputError
    try:
        from services.capstone_results import scenario_a_advisory_binding,publish_conditional_advisory
        binding=scenario_a_advisory_binding(request.tables,request.forecast_package_id) if request.forecast_package_id else None
        result=compare_capstone(request.tables, random_seed=request.random_seed,
                                central_random_seed=request.central_random_seed)
        if binding is not None:
            result['Advisory_Publication_ID']=publish_conditional_advisory(request.tables,result,binding,
                random_seed=request.random_seed,central_random_seed=request.central_random_seed)
            result['Forecast_Workload']=binding
        return result
    except FileNotFoundError as error:
        raise HTTPException(status_code=503,detail='Verified private Scenario A input package is unavailable.') from error
    except DirectHubInputError as error:
        raise HTTPException(status_code=422, detail=error.report.to_dict(orient='records')) from error
    except SimulationInputError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except (ValueError, TypeError) as error:
        raise HTTPException(status_code=422, detail='Invalid capstone decision or evidence input.') from error


@router.get('/capstone/advisory')
def get_conditional_advisory():
    """Read-only research recommendation; never an official approval record."""
    from services.capstone_results import conditional_advisory_response,read_conditional_advisory
    from services.staging_settings import StagingError
    try:
        return conditional_advisory_response(read_conditional_advisory())
    except StagingError as error:
        raise HTTPException(status_code=error.status,detail=dict(code=error.code,message=str(error))) from error
    except ValueError as error:
        raise HTTPException(status_code=409,detail='Conditional research evaluation is incomplete.') from error
