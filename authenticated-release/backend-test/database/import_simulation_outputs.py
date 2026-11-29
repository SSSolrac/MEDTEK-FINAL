import argparse
import json
from pathlib import Path
import tempfile
from io import BytesIO
import math
import re
import pandas as pd
from sqlalchemy.orm import Session
from analytics.simulation.runner import demand_workload_hash
from analytics.simulation.kpi_contract import KPI_CODE_MAP
from analytics.simulation.recommendation import build_manuscript_recommendation, comparable_cost_winner
from analytics.simulation.scoring_rules import manuscript_rule
from analytics.simulation.weighted_evaluation import build_weighted_evaluation, validate_rule
from database.weighted_evaluations import ensure_evaluation_schema, persist_evaluation
from database.import_manifest import (
    checked_database_path, find_import, import_transaction, register_import, snapshot_bundle,
)
from database.models import (
    CostResult,
    KPIResult,
    Recommendation,
    ScenarioResult,
    SimulationRun,
)
def nullable_float(value):
    if pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
def nullable_int(value):
    if pd.isna(value):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None
def nullable_text(value):
    if pd.isna(value):
        return None
    text = str(value).strip()
    return text if text else None
def make_code(value):
    text = str(value).strip().upper()
    text = re.sub(
        r"[^A-Z0-9]+",
        "_",
        text,
    )
    return text.strip("_")

COST_DEFINITIONS = [
    {
        "code": "SCENARIO_COMPARABLE_LOGISTICS_COST",
        "name": "Scenario-Comparable Logistics Cost",
        "amount": "Scenario_Comparable_Logistics_Cost",
        "status": "Scenario_Comparable_Status",
    },
    {
        "code":
            "SUPPLIER_INBOUND_TRANSPORT",
        "name":
            "Supplier Inbound Transportation Cost",
        "amount":
            "Supplier_Inbound_Transportation_Cost",
        "status":
            "Supplier_Inbound_Status",
    },
    {
        "code":
            "STOCK_TRANSFER_TRANSPORT",
        "name":
            "Stock Transfer Transportation Cost",
        "amount":
            "Stock_Transfer_Transportation_Cost",
        "status":
            "Stock_Transfer_Status",
    },
    {
        "code":
            "REPLENISHMENT_TRANSPORT",
        "name":
            "Replenishment Transportation Cost",
        "amount":
            "Replenishment_Transportation_Cost",
        "status":
            None,
    },
    {
        "code":
            "CUSTOMER_DELIVERY_TRANSPORT",
        "name":
            "Customer Delivery Transportation Cost",
        "amount":
            "Customer_Delivery_Transportation_Cost",
        "provisional_amount":
            "Customer_Delivery_Transportation_Cost_Provisional",
        "status":
            "Customer_Delivery_Transport_Status",
    },
    {
        "code":
            "INVENTORY_HOLDING",
        "name":
            "Inventory Holding Cost",
        "amount":
            "Inventory_Holding_Cost",
        "status":
            "Inventory_Holding_Status",
    },
    {
        "code":
            "FACILITY_WAREHOUSE",
        "name":
            "Facility / Warehouse Cost",
        "amount":
            "Facility_Warehouse_Cost",
        "provisional_amount":
            "Facility_Warehouse_Cost_Provisional",
        "status":
            "Facility_Warehouse_Status",
    },
    {
        "code":
            "OTHER_APPROVED_LOGISTICS",
        "name":
            "Other Approved Logistics Cost",
        "amount":
            "Other_Approved_Logistics_Cost",
        "status":
            "Other_Approved_Logistics_Status",
    },
    {
        "code":
            "KNOWN_PROVISIONAL_SUBTOTAL",
        "name":
            "Known / Provisional Logistics Cost Subtotal",
        "amount":
            "Known_Provisional_Logistics_Cost_Subtotal",
        "status":
            None,
    },
    {
        "code":
            "TOTAL_LOGISTICS_COST",
        "name":
            "Total Logistics Cost",
        "amount":
            "Total_Logistics_Cost",
        "status":
            "TLC_Status",
    },
]
def require_file(path):
    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}"
        )
def get_forecast_model_type(demand):
    if "Selected_Model" not in demand.columns:
        return "FORECAST_MODEL_NOT_RECORDED"
    values = (
        demand["Selected_Model"]
        .dropna()
        .astype(str)
        .str.strip()
    )
    values = values[
        values.ne("")
    ]
    unique_values = sorted(
        values.unique()
    )
    if not unique_values:
        return "FORECAST_MODEL_NOT_RECORDED"
    if len(unique_values) == 1:
        return unique_values[0][:50]
    return "SARIMA_ES_SELECTION"
def get_stockout_occurrence(
    kpi_frame,
    scenario,
):
    match = kpi_frame[
        kpi_frame["Scenario"]
        .astype(str)
        .str.upper()
        .eq(scenario)
        &
        kpi_frame["KPI"]
        .astype(str)
        .eq("Stockout Occurrence")
    ]
    if match.empty:
        return None
    return nullable_int(
        match.iloc[0]["Value"]
    )
def validate_forecast_link(connection, forecast_run_id, demand):
    run = connection.exec_driver_sql(
        "SELECT status FROM forecast_runs WHERE forecast_run_id = ?", (forecast_run_id,),
    ).first()
    if run is None or run[0] != "READY":
        raise ValueError("forecast_run_id must identify an existing READY forecast run.")
    columns = ["Product_ID", "Region", "Forecast_Week", "Product_Forecast_Qty", "Historical_Region_Share",
               "Regional_Forecast_Qty", "Physical_Product_Flag", "Product_Simulation_Eligible_Flag",
               "Simulation_Eligible_Flag"]
    rows = connection.exec_driver_sql(
        "SELECT product_id, region, forecast_week, product_forecast_quantity, historical_region_share, "
        "regional_forecast_quantity, physical_product_flag, product_simulation_eligible_flag, simulation_eligible_flag "
        "FROM forecast_demand_allocations WHERE forecast_run_id = ?", (forecast_run_id,),
    ).all()
    stored = pd.DataFrame(rows, columns=columns)
    if stored.empty:
        raise ValueError("Linked forecast must have stored allocations to validate the input bundle.")
    keys = ["Product_ID", "Region", "Forecast_Week"]
    def normalized(frame):
        frame = frame[columns].copy()
        for key in keys:
            frame[key] = frame[key].fillna("nan").astype(str)
        if frame.duplicated(keys).any():
            raise ValueError("Duplicate demand allocation keys.")
        return frame.set_index(keys).sort_index()
    supplied, expected = normalized(demand), normalized(stored)
    if not supplied.index.equals(expected.index):
        raise ValueError("Demand allocation scope does not match the explicit forecast_run_id.")
    for column in columns[3:6]:
        left = pd.to_numeric(supplied[column], errors="raise")
        right = pd.to_numeric(expected[column], errors="raise")
        both_missing = left.isna() & right.isna()
        equal = (left - right).abs().le(0.000001) | both_missing
        if not equal.all():
            raise ValueError(f"Demand {column} does not match the linked forecast allocations.")
    for column in columns[6:]:
        def flag(value):
            if pd.isna(value):
                return None
            text = str(value).strip().upper()
            if text in {"1", "1.0", "TRUE", "T", "YES", "Y", "READY", "ELIGIBLE"}:
                return True
            if text in {"0", "0.0", "FALSE", "F", "NO", "N"}:
                return False
            raise ValueError(f"Invalid demand flag: {value}")
        if supplied[column].map(flag).tolist() != expected[column].map(flag).tolist():
            raise ValueError(f"Demand {column} does not match the linked forecast allocations.")
    # The runner retains the CSV flag representation in its audit hash.
    # SQLite stores booleans as 0/1; use the already-validated supplied flag
    # representation while hashing the stored quantities and scope.
    hash_frame = expected.reset_index()
    hash_frame["Simulation_Eligible_Flag"] = supplied["Simulation_Eligible_Flag"].tolist()
    if demand_workload_hash(demand) != demand_workload_hash(hash_frame):
        raise ValueError("Demand workload does not match the linked forecast.")


def import_simulation_outputs(*, database_path, forecast_run_id, summary_path, kpi_path, cost_path, demand_path, archive_dir, scoring_rule=None):
    checked_database_path(database_path)
    if type(forecast_run_id) is not int or forecast_run_id <= 0:
        raise ValueError("An explicit positive forecast_run_id is required.")
    rule = validate_rule(manuscript_rule() if scoring_rule is None else scoring_rule)
    with tempfile.TemporaryDirectory(prefix="medtek-scoring-rule-") as directory:
        rule_path = Path(directory) / "SCORING_RULE.json"
        rule_path.write_text(json.dumps(rule, sort_keys=True, allow_nan=False))
        bundle = snapshot_bundle(
            "SIMULATION", {"run_summary": summary_path, "kpi_comparison": kpi_path,
                           "cost_comparison": cost_path, "demand_input": demand_path, "scoring_rule": rule_path},
            archive_dir, interpretation_version="SIMULATION_V3_WEIGHTED_EVALUATION", forecast_run_id=forecast_run_id,
        )
    rule = validate_rule(json.loads(bundle.content("scoring_rule")))
    summary = pd.read_csv(BytesIO(bundle.content("run_summary")), low_memory=False)
    kpis = pd.read_csv(BytesIO(bundle.content("kpi_comparison")), low_memory=False)
    costs = pd.read_csv(BytesIO(bundle.content("cost_comparison")), low_memory=False)
    demand = pd.read_csv(BytesIO(bundle.content("demand_input")), low_memory=False)
    if "TLC_Status" not in costs.columns:
        raise ValueError("Cost artifact must supply TLC_Status.")
    if summary.empty:
        raise ValueError(
            "SIM_RUN_SUMMARY.csv is empty."
        )
    if kpis.empty:
        raise ValueError(
            "SIM_KPI_COMPARISON.csv is empty."
        )
    scenarios = set(
        summary["Scenario"]
        .astype(str)
        .str.upper()
    )
    expected_scenarios = {
        "CENTRALIZED",
        "DECENTRALIZED",
    }
    if scenarios != expected_scenarios:
        raise ValueError(
            "Expected exactly CENTRALIZED and "
            "DECENTRALIZED in run summary. "
            f"Found: {sorted(scenarios)}"
        )
    if len(summary) != 2 or summary["Scenario"].astype(str).str.upper().duplicated().any():
        raise ValueError("Exactly one summary row per scenario is required.")
    for label, frame in [("KPI", kpis), ("cost", costs)]:
        if frame.empty or set(frame["Scenario"].astype(str).str.upper()) != expected_scenarios:
            raise ValueError(f"{label} artifacts must contain both scenarios.")
    if costs["Scenario"].astype(str).str.upper().duplicated().any():
        raise ValueError("Duplicate cost scenario rows.")
    codes = kpis["KPI"].map(lambda value: KPI_CODE_MAP.get(str(value).strip(), make_code(str(value).strip())))
    if pd.DataFrame({"Scenario": kpis["Scenario"].astype(str).str.upper(), "Code": codes}).duplicated().any():
        raise ValueError("Duplicate KPI codes per scenario.")
    seed_values = pd.to_numeric(summary["Random_Seed"], errors="raise")
    if seed_values.isna().any() or not seed_values.map(lambda x: math.isfinite(x) and float(x).is_integer()).all():
        raise ValueError("Each scenario must supply an integer seed.")
    if summary["Demand_Workload_SHA256"].isna().any():
        raise ValueError("Each scenario must supply a workload hash.")
    seeds = (
        summary["Random_Seed"]
        .dropna()
        .astype(int)
        .unique()
    )
    if len(seeds) != 1:
        raise ValueError(
            "Scenarios do not share one random seed."
        )
    workload_hashes = (
        summary["Demand_Workload_SHA256"]
        .dropna()
        .astype(str)
        .unique()
    )
    if len(workload_hashes) != 1:
        raise ValueError(
            "Scenarios do not share one demand "
            "workload hash."
        )
    random_seed = int(
        seeds[0]
    )
    workload_hash = str(
        workload_hashes[0]
    )
    if not re.fullmatch(r"[0-9a-f]{64}", workload_hash) or demand_workload_hash(demand) != workload_hash:
        raise ValueError("Summary workload hash does not match the supplied demand artifact.")
    horizon = None
    if (
        "Simulation_Horizon_Days"
        in costs.columns
        and costs[
            "Simulation_Horizon_Days"
        ].notna().any()
    ):
        horizon = nullable_float(
            costs[
                "Simulation_Horizon_Days"
            ].dropna().iloc[0]
        )
    if "Simulation_Horizon_Days" in costs.columns:
        horizons = pd.to_numeric(costs["Simulation_Horizon_Days"], errors="raise")
        if horizons.notna().any() and (horizons.isna().any() or horizons.nunique() != 1 or not horizons.gt(0).all() or not horizons.map(math.isfinite).all()):
            raise ValueError("Scenario horizons must be consistently supplied and positive.")
    with import_transaction(database_path) as connection, Session(bind=connection, join_transaction_mode="rollback_only") as db:
        validate_forecast_link(connection, forecast_run_id, demand)
        existing = find_import(connection, bundle)
        if existing is not None:
            return existing
        simulation_run = SimulationRun(
            forecast_run_id=forecast_run_id, random_seed=random_seed, workload_hash=workload_hash,
            simulation_horizon_days=horizon, status="READY",
            notes=(
                "Centralized and decentralized simulation completed successfully. Individual KPI and "
                "cost readiness statuses are stored separately."
            ),
        )
        db.add(simulation_run)
        db.flush()
        scenario_lookup = {}
        # ----------------------------------------------------
        # SCENARIO RESULTS
        # ----------------------------------------------------
        for _, row in summary.iterrows():
            scenario = (
                str(row["Scenario"])
                .strip()
                .upper()
            )
            stockout_occurrence = (
                get_stockout_occurrence(
                    kpis,
                    scenario,
                )
            )
            scenario_result = (
                ScenarioResult(
                    simulation_run_id=(
                        simulation_run
                        .simulation_run_id
                    ),
                    scenario_name=scenario,
                    status="READY",
                    # Do NOT populate logical_order_count
                    # from raw Demand_Events because
                    # decentralized regional splitting can
                    # create more raw event rows.
                    logical_order_count=None,
                    requested_quantity=(
                        nullable_float(
                            row.get(
                                "Requested_Qty"
                            )
                        )
                    ),
                    immediate_fulfilled_quantity=(
                        nullable_float(
                            row.get(
                                "Fulfilled_Qty_Immediate"
                            )
                        )
                    ),
                    completed_delivery_count=(
                        nullable_int(
                            row.get(
                                "Delivery_Completed_Events"
                            )
                        )
                    ),
                    stockout_event_count=(
                        stockout_occurrence
                    ),
                    notes=(
                        "Scenario summary imported from "
                        "SIM_RUN_SUMMARY.csv. "
                        "Logical customer-order count is "
                        "not inferred from raw Demand_Events."
                    ),
                )
            )
            db.add(
                scenario_result
            )
            db.flush()
            scenario_lookup[
                scenario
            ] = scenario_result
        # ----------------------------------------------------
        # KPI RESULTS
        # ----------------------------------------------------
        kpi_count = 0
        for _, row in kpis.iterrows():
            scenario = (
                str(row["Scenario"])
                .strip()
                .upper()
            )
            if scenario not in scenario_lookup:
                raise ValueError(
                    f"KPI scenario not found: {scenario}"
                )
            kpi_name = str(
                row["KPI"]
            ).strip()
            kpi_code = (
                KPI_CODE_MAP.get(
                    kpi_name,
                    make_code(
                        kpi_name
                    ),
                )
            )
            result = KPIResult(
                scenario_result_id=(
                    scenario_lookup[
                        scenario
                    ].scenario_result_id
                ),
                kpi_code=kpi_code,
                kpi_name=kpi_name,
                value=nullable_float(
                    row.get("Value")
                ),
                unit=nullable_text(
                    row.get("Unit")
                ),
                status=(
                    nullable_text(
                        row.get("Status")
                    )
                    or "NOT_READY"
                ),
                calculation_basis=(
                    nullable_text(
                        row.get(
                            "Definition"
                        )
                    )
                ),
                notes=(
                    nullable_text(
                        row.get("Notes")
                    )
                ),
            )
            db.add(result)
            kpi_count += 1
        # ----------------------------------------------------
        # COST RESULTS
        # ----------------------------------------------------
        cost_count = 0
        for _, row in costs.iterrows():
            scenario = (
                str(row["Scenario"])
                .strip()
                .upper()
            )
            if scenario not in scenario_lookup:
                raise ValueError(
                    f"Cost scenario not found: {scenario}"
                )
            tlc_status = (
                nullable_text(
                    row.get(
                        "TLC_Status"
                    )
                )
                or "NOT_READY"
            )
            for definition in COST_DEFINITIONS:
                amount_col = (
                    definition["amount"]
                )
                if amount_col not in costs.columns:
                    continue
                amount = nullable_float(
                    row.get(
                        amount_col
                    )
                )
                provisional_amount_col = (
                    definition.get(
                        "provisional_amount"
                    )
                )
                if (
                    amount is None
                    and provisional_amount_col
                    and provisional_amount_col
                    in costs.columns
                ):
                    amount = nullable_float(
                        row.get(
                            provisional_amount_col
                        )
                    )
                status_col = (
                    definition["status"]
                )
                if status_col:
                    status = (
                        nullable_text(
                            row.get(
                                status_col
                            )
                        )
                        or "NOT_READY"
                    )
                elif (
                    definition["code"]
                    == "KNOWN_PROVISIONAL_SUBTOTAL"
                ):
                    status = "PROVISIONAL"
                elif amount is not None:
                    status = "READY"
                else:
                    status = "NOT_READY"
                blocker = None
                if (
                    definition["code"]
                    == "TOTAL_LOGISTICS_COST"
                ):
                    blocker = (
                        nullable_text(
                            row.get(
                                "TLC_Blockers"
                            )
                        )
                    )
                if definition["code"] == "SCENARIO_COMPARABLE_LOGISTICS_COST":
                    blocker = nullable_text(row.get("Scenario_Comparable_Blockers"))
                # Provisional is a property of the individual
                # cost component, not of the overall TLC status.
                # A READY component stays READY even while final
                # TLC remains NOT_READY.
                provisional = (
                    "PROVISIONAL" in status.upper()
                    or definition["code"]
                    == "KNOWN_PROVISIONAL_SUBTOTAL"
                )
                result = CostResult(
                    scenario_result_id=(
                        scenario_lookup[
                            scenario
                        ].scenario_result_id
                    ),
                    cost_code=(
                        definition[
                            "code"
                        ]
                    ),
                    cost_name=(
                        definition[
                            "name"
                        ]
                    ),
                    amount=amount,
                    currency="PHP",
                    status=status,
                    cost_basis=(
                        "SIM_COST_COMPARISON"
                    ),
                    provisional_flag=(
                        provisional
                    ),
                    blocker_message=(
                        blocker
                    ),
                    notes=(
                        nullable_text(
                            row.get("Scenario_Comparable_Notes")
                            if definition["code"] == "SCENARIO_COMPARABLE_LOGISTICS_COST"
                            else row.get("Notes")
                        )
                    ),
                )
                db.add(result)
                cost_count += 1
        # Pure cost-service interpretation; persistence does not decide winners.
        ensure_evaluation_schema(connection)
        evaluation = build_weighted_evaluation(costs, kpis, scoring_rule=rule)
        persist_evaluation(db, simulation_run.simulation_run_id, evaluation)
        decision = build_manuscript_recommendation(costs, kpis, evaluation=evaluation)
        recommendation = Recommendation(
            simulation_run_id=simulation_run.simulation_run_id,
            **decision.persistence_fields(),
        )
        db.add(
            recommendation
        )
        db.flush()
        run_id = simulation_run.simulation_run_id
        register_import(connection, bundle, run_id)
    return run_id


def main():
    parser = argparse.ArgumentParser(description="Append-only stored simulation import (test/copy databases only).")
    parser.add_argument("--database", required=True)
    parser.add_argument("--forecast-run-id", type=int, required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--kpis", required=True)
    parser.add_argument("--costs", required=True)
    parser.add_argument("--demand", required=True)
    parser.add_argument("--archive-dir", required=True)
    parser.add_argument("--scoring-rule", help="Existing approved fixed scoring-rule JSON; archived with this import. No approval is inferred.")
    args = parser.parse_args()
    run_id = import_simulation_outputs(
        database_path=args.database, forecast_run_id=args.forecast_run_id, summary_path=args.summary,
        kpi_path=args.kpis, cost_path=args.costs, demand_path=args.demand, archive_dir=args.archive_dir,
        scoring_rule=json.loads(Path(args.scoring_rule).read_text()) if args.scoring_rule else None,
    )
    print("Simulation run ID:", run_id)


if __name__ == "__main__":
    main()
