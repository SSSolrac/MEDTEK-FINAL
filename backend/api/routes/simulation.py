from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database.database import get_db
from database.weighted_evaluations import read_evaluation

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
            kpi_data.append(
                {
                    "code": kpi.kpi_code,
                    "name": kpi.kpi_name,
                    "value": (
                        float(kpi.value)
                        if kpi.value is not None
                        else None
                    ),
                    "unit": kpi.unit,
                    "status": kpi.status,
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
            cost_data.append(
                {
                    "code": cost.cost_code,
                    "name": cost.cost_name,
                    "amount": (
                        float(cost.amount)
                        if cost.amount is not None
                        else None
                    ),
                    "currency": cost.currency,
                    "status": cost.status,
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

    if recommendation is None:
        raise HTTPException(
            status_code=404,
            detail="Recommendation not found.",
        )

    evaluation = read_evaluation(db, simulation_run_id)
    final_scenario = recommendation.recommended_scenario if evaluation['evaluation_status'] == 'READY' else None
    final_status = recommendation.status if final_scenario is not None or recommendation.recommended_scenario is None else 'NOT_READY'
    return {
        "simulation_run_id":
            simulation_run_id,

        "status":
            final_status,

        "recommended_scenario":
            final_scenario,

        "cost_winner":
            recommendation.cost_winner,

        "service_winner":
            recommendation.service_winner,

        "cost_comparison_status":
            recommendation.cost_comparison_status,

        "service_comparison_status":
            recommendation.service_comparison_status,

        "summary":
            recommendation.recommendation_summary,

        "recommendation_summary":
            recommendation.recommendation_summary,

        "rationale":
            recommendation.rationale,
        "evaluation_status": evaluation['evaluation_status'],
        "scoring_rule_version": evaluation['scoring_rule_version'],
        "centralized_score": evaluation['centralized_score'],
        "decentralized_score": evaluation['decentralized_score'],
        "score_difference": evaluation['score_difference'],
        "scoring_blockers": evaluation['evaluation_blockers'],
        "diagnostic_status": recommendation.status,
        "diagnostic_recommended_scenario": recommendation.recommended_scenario,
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
        raise HTTPException(status_code=422, detail=error.report.to_dict(orient='records')) from error


class CapstoneEvaluationRequest(BaseModel):
    tables: dict[str, list[dict]]
    random_seed: int = Field(ge=0, strict=True)


@router.post('/capstone/evaluate')
def evaluate_capstone_inputs(request: CapstoneEvaluationRequest):
    """Explicit in-memory evaluation, independent of historical/production runs."""
    import json
    from services.capstone_simulation import evaluate_capstone
    from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
    try:
        result = evaluate_capstone(request.tables, random_seed=request.random_seed)
    except DirectHubInputError as error:
        raise HTTPException(status_code=422, detail=error.report.to_dict(orient='records')) from error
    return dict(Execution_Mode='ISOLATED_IN_MEMORY', Service_Status='SIMULATED',
        Topology_Definition_Status='CLIENT_DEFINED_CAPSTONE_REQUIREMENT',
        Terminal_Policy='EXPLICIT_SUPPLIER_PLAN_WITH_RETAINED_FIFO_BACKORDERS',
        Production_Runner_Registered=False, Readiness=result.readiness,
        KPI_Results=json.loads(result.kpi_summary.to_json(orient='records')),
        Cost_Results=json.loads(result.cost_summary.to_json(orient='records')),
        Demand_Requirements=len(result.requirements), Event_Count=len(result.events))


class CapstoneComparisonRequest(CapstoneEvaluationRequest):
    central_random_seed: int = Field(ge=0, strict=True)


@router.post('/capstone/compare')
def compare_capstone_inputs(request: CapstoneComparisonRequest):
    from services.capstone_simulation import compare_capstone
    from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
    from analytics.simulation.engine import SimulationInputError
    try:
        return compare_capstone(request.tables, random_seed=request.random_seed,
                                central_random_seed=request.central_random_seed)
    except DirectHubInputError as error:
        raise HTTPException(status_code=422, detail=error.report.to_dict(orient='records')) from error
    except SimulationInputError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
