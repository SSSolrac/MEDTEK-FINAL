from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from analytics.simulation.comparable_cost import build_scenario_comparable_cost
from analytics.simulation.costing import (
    build_cost_summary,
)
from analytics.simulation.engine import (
    CENTRALIZED,
    DECENTRALIZED,
    MedTekSimulation,
    SimulationInputError,
)
from analytics.simulation.kpi import build_kpi_summary
from analytics.simulation.recommendation import build_recommendation, build_manuscript_recommendation
from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from analytics.simulation.validation import (
    blockers,
    production_ready,
    validate_simulation_inputs,
    validation_summary,
)


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]

INPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "simulation_inputs"
)

OUTPUT_ROOT = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "simulation_runs"
)

DEMAND_CSV = INPUT_DIR / "SIM_DEMAND_INPUT.csv"
INVENTORY_POLICY_CSV = INPUT_DIR / "SIM_INVENTORY_POLICY.csv"
HUB_REGION_MAP_CSV = INPUT_DIR / "SIM_HUB_REGION_MAP.csv"
CLIENT_LEAD_TIME_RULES_CSV = (
    INPUT_DIR
    / "SIM_CLIENT_LEAD_TIME_RULES.csv"
)

PRODUCT_MASTER_CSV = (
    INPUT_DIR
    / "SIM_PRODUCT_MASTER.csv"
)

SATELLITE_PRODUCT_POLICY_CSV = (
    INPUT_DIR
    / "SIM_SATELLITE_PRODUCT_POLICY.csv"
)

ROUTE_PARAMETER_MASTER_CSV = (
    INPUT_DIR
    / "SIM_ROUTE_PARAMETER_MASTER.csv"
)

OPERATING_COST_REFERENCE_CSV = (
    INPUT_DIR
    / "SIM_OPERATING_COST_REFERENCE.csv"
)

ASSUMPTION_REGISTER_CSV = (
    INPUT_DIR
    / "SIM_ASSUMPTION_REGISTER.csv"
)

INBOUND_COST_REFERENCE_CSV = (
    INPUT_DIR
    / "SIM_INBOUND_COST_REFERENCE.csv"
)

TWO_GO_RATE_REFERENCE_CSV = (
    INPUT_DIR
    / "SIM_2GO_RATE_REFERENCE.csv"
)

TWO_GO_LAND_RATE_GROUP_MAP_CSV = (
    INPUT_DIR
    / "SIM_2GO_LAND_RATE_GROUP_MAP.csv"
)

TWO_GO_PORT_CLUSTER_MAP_CSV = (
    INPUT_DIR
    / "SIM_2GO_PORT_CLUSTER_MAP.csv"
)

SHIPPING_WEIGHT_NORMALIZATION_CSV = (
    BACKEND_DIR
    / "data"
    / "model_ready"
    / "simulation"
    / "SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL.csv"
)


# ============================================================
# HELPERS
# ============================================================

def read_required(
    path: Path,
    label: str,
) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"{label} not found:\n{path}"
        )

    frame = pd.read_csv(
        path,
        low_memory=False,
    )

    if frame.empty:
        raise SimulationInputError(
            f"{label} is empty:\n{path}"
        )

    return frame


def _eligible_flag(
    series: pd.Series,
) -> pd.Series:
    """
    Convert common eligibility values to concrete bool.

    This mirrors the simulation-input convention without relying
    on nullable booleans that can propagate <NA>.
    """
    numeric = pd.to_numeric(
        series,
        errors="coerce",
    )

    text = (
        series.astype("string")
        .str.strip()
        .str.upper()
    )

    return (
        numeric.eq(1)
        | text.isin(
            {
                "TRUE",
                "T",
                "YES",
                "Y",
                "1",
                "1.0",
                "READY",
                "ELIGIBLE",
            }
        )
    ).fillna(False).astype(bool)


def demand_workload_hash(
    demand: pd.DataFrame,
) -> str:
    """
    Hash the exact simulation-eligible forecast workload.

    Both centralized and decentralized scenarios must receive
    this same workload hash.
    """
    cols = [
        "Product_ID",
        "Region",
        "Forecast_Week",
        "Regional_Forecast_Qty",
        "Simulation_Eligible_Flag",
    ]

    missing = [
        col
        for col in cols
        if col not in demand.columns
    ]

    if missing:
        raise SimulationInputError(
            "Cannot hash demand; missing: "
            + ", ".join(missing)
        )

    frame = demand[cols].copy()

    frame = frame[
        _eligible_flag(
            frame["Simulation_Eligible_Flag"]
        )
    ].copy()

    frame["Product_ID"] = (
        frame["Product_ID"]
        .astype("string")
        .str.strip()
    )

    frame["Region"] = (
        frame["Region"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    frame["Forecast_Week"] = (
        pd.to_datetime(
            frame["Forecast_Week"],
            errors="coerce",
        )
        .dt.strftime("%Y-%m-%d")
    )

    frame["Regional_Forecast_Qty"] = (
        pd.to_numeric(
            frame["Regional_Forecast_Qty"],
            errors="coerce",
        )
        .round(8)
    )

    if frame["Forecast_Week"].isna().any():
        raise SimulationInputError(
            "Cannot hash demand: invalid Forecast_Week."
        )

    if frame["Regional_Forecast_Qty"].isna().any():
        raise SimulationInputError(
            "Cannot hash demand: invalid Regional_Forecast_Qty."
        )

    frame = frame.sort_values(
        [
            "Forecast_Week",
            "Product_ID",
            "Region",
        ],
        kind="stable",
    )

    payload = frame.to_csv(
        index=False,
    ).encode("utf-8")

    return hashlib.sha256(
        payload
    ).hexdigest()


def dataframe_hash(
    frame: pd.DataFrame,
) -> str:
    """
    Stable audit hash for a loaded simulation input table.
    """
    normalized = frame.copy()

    normalized = normalized.reindex(
        sorted(normalized.columns),
        axis=1,
    )

    normalized = normalized.fillna(
        "<NA>"
    )

    sort_cols = list(
        normalized.columns
    )

    if sort_cols:
        try:
            normalized = normalized.sort_values(
                sort_cols,
                kind="stable",
            )
        except TypeError:
            # Mixed object types can be non-orderable.
            # The CSV payload is still deterministic for the
            # source file's row order.
            pass

    payload = normalized.to_csv(
        index=False,
    ).encode("utf-8")

    return hashlib.sha256(
        payload
    ).hexdigest()


def _event_count(
    events: pd.DataFrame,
    event_type: str,
) -> int:
    if (
        events.empty
        or "Event_Type" not in events.columns
    ):
        return 0

    return int(
        events["Event_Type"]
        .astype("string")
        .eq(event_type)
        .sum()
    )


def _event_quantity(
    events: pd.DataFrame,
    event_type: str,
    column: str = "Quantity",
) -> float:
    if (
        events.empty
        or "Event_Type" not in events.columns
        or column not in events.columns
    ):
        return 0.0

    mask = (
        events["Event_Type"]
        .astype("string")
        .eq(event_type)
    )

    return float(
        pd.to_numeric(
            events.loc[
                mask,
                column,
            ],
            errors="coerce",
        )
        .fillna(0.0)
        .sum()
    )


# ============================================================
# RUN ONE SCENARIO
# ============================================================

def run_one(
    *,
    scenario: str,
    demand: pd.DataFrame,
    policy: pd.DataFrame,
    hub_map: pd.DataFrame,
    client_lead_time_rules: pd.DataFrame,
    product_master: pd.DataFrame,
    route_master: pd.DataFrame,
    operating_cost_reference: pd.DataFrame,
    assumption_register: pd.DataFrame,
    inbound_cost_reference: pd.DataFrame,
    two_go_rates: pd.DataFrame,
    two_go_land_map: pd.DataFrame,
    two_go_port_cluster_map: pd.DataFrame,
    shipping_weights: pd.DataFrame,
    allow_provisional_customer_transport: bool,
    random_seed: int,
    workload_hash: str,
) -> dict:
    sim = MedTekSimulation(
        scenario=scenario,
        demand=demand,
        inventory_policy=policy,
        hub_region_map=hub_map,
        client_lead_time_rules=(
            client_lead_time_rules
        ),
        allow_partial_fulfillment=True,
        backorder_allowed=True,
        random_seed=random_seed,
    )

    events, snapshot = sim.run()

    out_dir = (
        OUTPUT_ROOT
        / scenario.lower()
    )
    out_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    event_path = (
        out_dir
        / "SIM_EVENT_LOG.csv"
    )

    inventory_path = (
        out_dir
        / "SIM_FINAL_INVENTORY_SNAPSHOT.csv"
    )

    events.to_csv(
        event_path,
        index=False,
    )

    snapshot.to_csv(
        inventory_path,
        index=False,
    )

    cost_result = build_cost_summary(
        scenario=scenario,
        events=events,
        inventory_snapshot=snapshot,
        product_master=product_master,
        route_master=route_master,
        operating_cost_reference=(
            operating_cost_reference
        ),
        assumption_register=(
            assumption_register
        ),
        inbound_cost_reference=(
            inbound_cost_reference
        ),
        two_go_rates=two_go_rates,
        two_go_land_map=two_go_land_map,
        two_go_port_cluster_map=two_go_port_cluster_map,
        shipping_weights=shipping_weights,
        allow_provisional_customer_transport=(
            allow_provisional_customer_transport
        ),
    )

    cost_summary = (
        cost_result.summary
    )
    cost_detail = (
        cost_result.detail
    )

    cost_summary_path = (
        out_dir
        / "SIM_COST_SUMMARY.csv"
    )

    cost_detail_path = (
        out_dir
        / "SIM_COST_DETAIL.csv"
    )

    cost_summary.to_csv(
        cost_summary_path,
        index=False,
    )

    cost_detail.to_csv(
        cost_detail_path,
        index=False,
    )

    kpi_summary = build_kpi_summary(
        events,
        scenario=scenario,
        inventory_snapshot=snapshot,
        cost_summary=cost_summary,
        resource_summary=None,
    )

    kpi_path = (
        out_dir
        / "SIM_KPI_SUMMARY.csv"
    )

    kpi_summary.to_csv(
        kpi_path,
        index=False,
    )

    requested_qty = _event_quantity(
        events,
        "DEMAND_ARRIVAL",
        "Requested_Qty",
    )

    fulfilled_qty = _event_quantity(
        events,
        "FULFILLMENT",
        "Fulfilled_Qty",
    )

    unfulfilled_qty = _event_quantity(
        events,
        "STOCKOUT",
        "Unfulfilled_Qty",
    )

    return {
        "Scenario": scenario,
        "Random_Seed": int(random_seed),
        "Demand_Workload_SHA256": workload_hash,
        "Event_Rows": int(len(events)),
        "Final_Inventory_Rows": int(
            len(snapshot)
        ),
        "Demand_Events": _event_count(
            events,
            "DEMAND_ARRIVAL",
        ),
        "Requested_Qty": requested_qty,
        "Fulfilled_Qty_Immediate": fulfilled_qty,
        "Unfulfilled_Qty_At_Demand": unfulfilled_qty,
        "Raw_Stockout_Records": _event_count(
            events,
            "STOCKOUT",
        ),
        "Fallback_Routing_Events": _event_count(
            events,
            "FALLBACK_ROUTING",
        ),
        "Inventory_Review_Events": _event_count(
            events,
            "INVENTORY_REVIEW",
        ),
        "Supplier_Replenishment_Orders": _event_count(
            events,
            "REPLENISHMENT_ORDER",
        ),
        "Supplier_Replenishment_Receipts": _event_count(
            events,
            "REPLENISHMENT_RECEIPT",
        ),
        "Stock_Transfer_Dispatches": _event_count(
            events,
            "STOCK_TRANSFER_DISPATCH",
        ),
        "Stock_Transfer_Receipts": _event_count(
            events,
            "STOCK_TRANSFER_RECEIPT",
        ),
        "Transfer_Backorder_Events": _event_count(
            events,
            "TRANSFER_BACKORDER",
        ),
        "Backorder_Fulfillment_Events": _event_count(
            events,
            "BACKORDER_FULFILLMENT",
        ),
        "Delivery_Completed_Events": _event_count(
            events,
            "DELIVERY_COMPLETED",
        ),
        "Customer_Delivery_Qty": _event_quantity(
            events,
            "DELIVERY_COMPLETED",
            "Quantity",
        ),
        "KPI_Ready_Count": int(
            kpi_summary[
                "Status"
            ].eq("READY").sum()
        ),
        "KPI_Not_Ready_Count": int(
            kpi_summary[
                "Status"
            ].eq("NOT_READY").sum()
        ),
        "Event_Log": str(event_path),
        "Final_Inventory": str(
            inventory_path
        ),
        "Cost_Summary": str(
            cost_summary_path
        ),
        "Cost_Detail": str(
            cost_detail_path
        ),
        "TLC_Status": str(
            cost_summary.iloc[0][
                "TLC_Status"
            ]
        ),
        "Known_Provisional_Logistics_Cost_Subtotal": (
            pd.to_numeric(
                pd.Series(
                    [
                        cost_summary.iloc[0][
                            "Known_Provisional_Logistics_Cost_Subtotal"
                        ]
                    ]
                ),
                errors="coerce",
            ).iloc[0]
        ),
        "KPI_Summary": str(
            kpi_path
        ),
        "_EVENT_FRAME": events,
        "_KPI_FRAME": kpi_summary,
        "_COST_FRAME": cost_summary,
        "_COST_DETAIL_FRAME": cost_detail,
    }


# ============================================================
# MAIN
# ============================================================

def _legacy_main_disabled():
    raise SimulationInputError("Fixed-path company execution is disabled; use a validated versioned context")
    parser = argparse.ArgumentParser(
        description=(
            "Run the MedTek SimPy centralized and/or "
            "decentralized logistics simulation."
        )
    )

    parser.add_argument(
        "--scenario",
        choices=[
            "CENTRALIZED",
            "DECENTRALIZED",
            "BOTH",
        ],
        default="BOTH",
        help=(
            "Scenario to run. BOTH uses the exact same "
            "forecast workload for both scenarios."
        ),
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help=(
            "Random seed used by stochastic client lead-time "
            "sampling. Default: 42."
        ),
    )

    parser.add_argument(
        "--allow-provisional-customer-transport-cost",
        action="store_true",
        help=(
            "Retained for compatibility. Customer-delivery costs remain "
            "provisional diagnostics; this flag does not approve shipment "
            "conversion or historical reference suitability for strict TLC."
        ),
    )

    args = parser.parse_args()

    demand = read_required(
        DEMAND_CSV,
        "SIM_DEMAND_INPUT",
    )

    policy = read_required(
        INVENTORY_POLICY_CSV,
        "SIM_INVENTORY_POLICY",
    )

    hub_map = read_required(
        HUB_REGION_MAP_CSV,
        "SIM_HUB_REGION_MAP",
    )

    client_lead_time_rules = (
        read_required(
            CLIENT_LEAD_TIME_RULES_CSV,
            "SIM_CLIENT_LEAD_TIME_RULES",
        )
    )

    product_master = read_required(
        PRODUCT_MASTER_CSV,
        "SIM_PRODUCT_MASTER",
    )

    satellite_product_policy = (
        read_required(
            SATELLITE_PRODUCT_POLICY_CSV,
            "SIM_SATELLITE_PRODUCT_POLICY",
        )
    )

    route_master = read_required(
        ROUTE_PARAMETER_MASTER_CSV,
        "SIM_ROUTE_PARAMETER_MASTER",
    )

    operating_cost_reference = read_required(
        OPERATING_COST_REFERENCE_CSV,
        "SIM_OPERATING_COST_REFERENCE",
    )

    assumption_register = read_required(
        ASSUMPTION_REGISTER_CSV,
        "SIM_ASSUMPTION_REGISTER",
    )

    inbound_cost_reference = read_required(
        INBOUND_COST_REFERENCE_CSV,
        "SIM_INBOUND_COST_REFERENCE",
    )

    two_go_rates = read_required(
        TWO_GO_RATE_REFERENCE_CSV,
        "SIM_2GO_RATE_REFERENCE",
    )

    two_go_land_map = read_required(
        TWO_GO_LAND_RATE_GROUP_MAP_CSV,
        "SIM_2GO_LAND_RATE_GROUP_MAP",
    )

    two_go_port_cluster_map = read_required(
        TWO_GO_PORT_CLUSTER_MAP_CSV,
        "SIM_2GO_PORT_CLUSTER_MAP",
    )

    shipping_weights = read_required(
        SHIPPING_WEIGHT_NORMALIZATION_CSV,
        "SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL",
    )

    preflight = validate_simulation_inputs(
        demand=demand,
        inventory_policy=policy,
        hub_region_map=hub_map,
        product_master=product_master,
        client_lead_time_rules=(
            client_lead_time_rules
        ),
        satellite_product_policy=(
            satellite_product_policy
        ),
    )

    OUTPUT_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    preflight_path = (
        OUTPUT_ROOT
        / "SIM_PREFLIGHT_VALIDATION.csv"
    )

    preflight.to_csv(
        preflight_path,
        index=False,
    )

    preflight_summary = (
        validation_summary(
            preflight
        )
    )

    print("=" * 76)
    print("MEDTEK SIMULATION PREFLIGHT")
    print("=" * 76)
    print(
        pd.DataFrame(
            [preflight_summary]
        ).to_string(
            index=False
        )
    )

    if not production_ready(
        preflight
    ):
        failed = blockers(
            preflight
        )

        print()
        print("BLOCKERS")
        print(
            failed.to_string(
                index=False
            )
        )

        raise SimulationInputError(
            "Simulation preflight failed. "
            f"See {preflight_path}"
        )

    workload_hash = (
        demand_workload_hash(
            demand
        )
    )

    input_hashes = {
        "Demand_Workload_SHA256":
            workload_hash,
        "Inventory_Policy_SHA256":
            dataframe_hash(policy),
        "Hub_Region_Map_SHA256":
            dataframe_hash(hub_map),
        "Client_Lead_Time_Rules_SHA256":
            dataframe_hash(
                client_lead_time_rules
            ),
        "Route_Parameter_Master_SHA256":
            dataframe_hash(
                route_master
            ),
        "Operating_Cost_Reference_SHA256":
            dataframe_hash(
                operating_cost_reference
            ),
        "Assumption_Register_SHA256":
            dataframe_hash(
                assumption_register
            ),
        "Inbound_Cost_Reference_SHA256":
            dataframe_hash(
                inbound_cost_reference
            ),
        "Two_GO_Rate_Reference_SHA256":
            dataframe_hash(
                two_go_rates
            ),
        "Two_GO_Land_Rate_Group_Map_SHA256":
            dataframe_hash(
                two_go_land_map
            ),
        "Two_GO_Port_Cluster_Map_SHA256":
            dataframe_hash(
                two_go_port_cluster_map
            ),
        "Shipping_Weight_Normalization_SHA256":
            dataframe_hash(
                shipping_weights
            ),
    }

    print("=" * 76)
    print("MEDTEK SIMPY SIMULATION")
    print("=" * 76)
    print(
        "Demand workload SHA256:",
        workload_hash,
    )
    print(
        "Random seed:",
        args.seed,
    )
    print()

    scenarios = (
        [
            CENTRALIZED,
            DECENTRALIZED,
        ]
        if args.scenario == "BOTH"
        else [args.scenario]
    )

    results = []

    for scenario in scenarios:
        print(
            f"Running {scenario}..."
        )

        result = run_one(
            scenario=scenario,
            demand=demand,
            policy=policy,
            hub_map=hub_map,
            client_lead_time_rules=(
                client_lead_time_rules
            ),
            product_master=product_master,
            route_master=route_master,
            operating_cost_reference=(
                operating_cost_reference
            ),
            assumption_register=(
                assumption_register
            ),
            inbound_cost_reference=(
                inbound_cost_reference
            ),
            two_go_rates=two_go_rates,
            two_go_land_map=two_go_land_map,
            two_go_port_cluster_map=two_go_port_cluster_map,
            shipping_weights=shipping_weights,
            allow_provisional_customer_transport=(
                args.allow_provisional_customer_transport_cost
            ),
            random_seed=args.seed,
            workload_hash=workload_hash,
        )

        result.update(
            {
                key: value
                for key, value
                in input_hashes.items()
                if key
                != "Demand_Workload_SHA256"
            }
        )

        results.append(
            result
        )

        print(
            f"  Events: "
            f"{result['Event_Rows']}"
        )
        print(
            f"  Demand events: "
            f"{result['Demand_Events']}"
        )
        print(
            f"  Raw stockout records: "
            f"{result['Raw_Stockout_Records']}"
        )

        logical_stockout_row = result["_KPI_FRAME"][
            result["_KPI_FRAME"]["KPI"].eq(
                "Stockout Occurrence"
            )
        ]

        if not logical_stockout_row.empty:
            logical_stockouts = logical_stockout_row.iloc[0]["Value"]
            print(
                f"  Logical stockout occurrence KPI: "
                f"{int(logical_stockouts)}"
            )

        print(
            f"  Customer delivery completions: "
            f"{result['Delivery_Completed_Events']}"
        )
        print(
            f"  TLC status: "
            f"{result['TLC_Status']}"
        )

        known_cost = result[
            "Known_Provisional_Logistics_Cost_Subtotal"
        ]

        if pd.notna(
            known_cost
        ):
            print(
                "  Known/provisional logistics cost subtotal: "
                f"PHP {float(known_cost):,.2f}"
            )

        if scenario == DECENTRALIZED:
            print(
                f"  Satellite inventory reviews: "
                f"{result['Inventory_Review_Events']}"
            )
            print(
                f"  Stock-transfer dispatches: "
                f"{result['Stock_Transfer_Dispatches']}"
            )
            print(
                f"  Manila fallback events: "
                f"{result['Fallback_Routing_Events']}"
            )

        print()

    scenario_events = {result["Scenario"]: result.pop("_EVENT_FRAME") for result in results}

    kpi_frames = [
        result.pop(
            "_KPI_FRAME"
        )
        for result in results
    ]

    cost_frames = [
        result.pop(
            "_COST_FRAME"
        )
        for result in results
    ]

    cost_detail_frames = [
        result.pop(
            "_COST_DETAIL_FRAME"
        )
        for result in results
    ]

    OUTPUT_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary = pd.DataFrame(
        results
    )

    kpi_comparison = pd.concat(
        kpi_frames,
        ignore_index=True,
    )

    kpi_comparison_path = (
        OUTPUT_ROOT
        / "SIM_KPI_COMPARISON.csv"
    )

    kpi_comparison.to_csv(
        kpi_comparison_path,
        index=False,
    )

    cost_comparison = pd.concat(
        cost_frames,
        ignore_index=True,
    )

    cost_comparison = build_scenario_comparable_cost(
        cost_comparison,
        cost_details={result["Scenario"]: detail for result, detail in zip(results, cost_detail_frames)},
        scenario_events=scenario_events,
        assumption_register=assumption_register,
    )
    for scenario in scenarios:
        cost_comparison[cost_comparison["Scenario"].eq(scenario)].to_csv(
            OUTPUT_ROOT / scenario.lower() / "SIM_COST_SUMMARY.csv", index=False,
        )

    cost_comparison_path = (
        OUTPUT_ROOT
        / "SIM_COST_COMPARISON.csv"
    )

    cost_comparison.to_csv(
        cost_comparison_path,
        index=False,
    )

    cost_detail_all = pd.concat(
        cost_detail_frames,
        ignore_index=True,
    )

    cost_detail_all_path = (
        OUTPUT_ROOT
        / "SIM_COST_DETAIL_ALL.csv"
    )

    cost_detail_all.to_csv(
        cost_detail_all_path,
        index=False,
    )

    summary_path = (
        OUTPUT_ROOT
        / "SIM_RUN_SUMMARY.csv"
    )

    summary.to_csv(
        summary_path,
        index=False,
    )

    diagnostic = build_recommendation(cost_comparison, kpi_comparison)
    evaluation = build_weighted_evaluation(cost_comparison, kpi_comparison)
    (OUTPUT_ROOT / "SIM_WEIGHTED_EVALUATION.json").write_text(json.dumps(evaluation, indent=2) + "\n")
    decision = build_manuscript_recommendation(cost_comparison, kpi_comparison, evaluation=evaluation)
    recommendation_path = OUTPUT_ROOT / "SIM_RECOMMENDATION.json"
    recommendation_path.write_text(json.dumps({**decision.as_dict(), "diagnostic_status": diagnostic.status, "evaluation_status": evaluation["evaluation_status"], "scoring_rule_version": evaluation["scoring_rule_version"]}, indent=2) + "\n")
    print("RECOMMENDATION")
    print(decision.recommendation_summary)
    print(decision.rationale)
    print("Saved:", recommendation_path)
    print()

    print("RUN SUMMARY")
    print(
        summary.to_string(
            index=False
        )
    )

    print()
    print(
        "Saved:",
        summary_path,
    )
    print(
        "Saved:",
        kpi_comparison_path,
    )
    print(
        "Saved:",
        cost_comparison_path,
    )
    print(
        "Saved:",
        cost_detail_all_path,
    )
    print(
        "Saved:",
        preflight_path,
    )

    print()
    print("COST COMPARISON")
    cost_display_cols = [
        col
        for col
        in [
            "Scenario",
            "Scenario_Comparable_Logistics_Cost",
            "Scenario_Comparable_Status",
            "Known_Provisional_Logistics_Cost_Subtotal",
            "Customer_Delivery_2GO_Fallback_Cost",
            "Customer_Delivery_2GO_Residual_Provisional_Cost",
            "Customer_Delivery_2GO_Residual_Event_Count",
            "Customer_Delivery_2GO_Residual_Quantity",
            "Total_Logistics_Cost",
            "TLC_Status",
            "TLC_Blockers",
        ]
        if col
        in cost_comparison.columns
    ]
    print(
        cost_comparison[
            cost_display_cols
        ].to_string(
            index=False
        )
    )

    print()
    print("KPI COMPARISON")
    print(
        kpi_comparison[
            [
                "Scenario",
                "KPI",
                "Value",
                "Unit",
                "Status",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("IMPORTANT")
    print(
        "- CENTRALIZED and DECENTRALIZED use the same "
        "simulation-eligible forecast workload hash."
    )
    print(
        "- The runner passes SIM_CLIENT_LEAD_TIME_RULES "
        "to the engine so MedTek-provided lead-time ranges "
        "remain explicit and traceable."
    )
    print(
        "- --seed controls stochastic Air/Land and Sea "
        "lead-time sampling for reproducibility."
    )
    print(
        "- Customer delivery uses MODEL_DESIGN geography proxy v1: "
        "Manila->Luzon LAND; Manila->Visayas/Mindanao SEA; "
        "Cebu->Visayas LAND; CDO/Davao->Mindanao LAND. "
        "This is not represented as a client-provided per-order rule."
    )
    print(
        "- Lead Time uses original demand-to-final-delivery time. "
        "OTIF uses the upper bound of the selected MedTek lead-time "
        "range as the model on-time threshold; this is not a contractual SLA."
    )
    print(
        "- Costing now produces scenario cost summaries and detail rows. "
        "Known/provisional subtotal must not be presented as final TLC."
    )
    print(
        "- Final TLC stays NOT_READY while required cost boundaries remain "
        "unresolved, including the approved annual holding-cost rate and "
        "Supplier->Manila direct transportation cost."
    )
    print(
        "- Manila/HQ employee operating cost is not silently treated as zero. "
        "The facility layer remains incomplete until that baseline is supplied."
    )
    print(
        "- Customer-delivery costing keeps historical origin+mode evidence as "
        "priority 1 and uses the prepared 2GO rate-card fallback only where "
        "historical LAND delivery cost is unavailable."
    )
    print(
        "- The 2GO LAND rate-group map and shipping-weight normalization contain "
        "documented project assumptions. Residual unresolved weights use only the "
        "first-5-kg base band as a flagged lower-bound cost."
    )
    print(
        "- Customer-delivery costs remain provisional pending documented "
        "shipment conversion and reference-suitability review. The legacy "
        "--allow-provisional-customer-transport-cost flag cannot approve TLC."
    )
    print(
        "- Resource utilization remains NOT_READY until a defensible "
        "capacity denominator is available."
    )




# Governed output contexts are an additive boundary; preserve legacy callers.
_legacy_run_one = run_one

def _run_governed_one(
    *,
    context,
    scenario: str,
    demand: pd.DataFrame,
    policy: pd.DataFrame,
    hub_map: pd.DataFrame,
    client_lead_time_rules: pd.DataFrame,
    product_master: pd.DataFrame,
    route_master: pd.DataFrame,
    operating_cost_reference: pd.DataFrame,
    assumption_register: pd.DataFrame,
    inbound_cost_reference: pd.DataFrame,
    two_go_rates: pd.DataFrame,
    two_go_land_map: pd.DataFrame,
    two_go_port_cluster_map: pd.DataFrame,
    shipping_weights: pd.DataFrame,
    allow_provisional_customer_transport: bool,
    random_seed: int,
    workload_hash: str,
    supplier_routes: pd.DataFrame | None = None,
) -> dict:
    if context.workload_hash != workload_hash:
        raise SimulationInputError("Run context workload mismatch")
    out_dir = context.output(scenario)
    engine = MedTekSimulation
    extras = {}
    if supplier_routes is not None:
        from compliance.direct_engine import DirectHubSimulation
        engine = DirectHubSimulation
        extras['supplier_routes'] = supplier_routes
    sim = engine(
        **extras,
        scenario=scenario,
        demand=demand,
        inventory_policy=policy,
        hub_region_map=hub_map,
        client_lead_time_rules=(
            client_lead_time_rules
        ),
        allow_partial_fulfillment=True,
        backorder_allowed=True,
        random_seed=random_seed,
    )

    events, snapshot = sim.run()

    event_path = (
        out_dir
        / "SIM_EVENT_LOG.csv"
    )

    inventory_path = (
        out_dir
        / "SIM_FINAL_INVENTORY_SNAPSHOT.csv"
    )

    events.to_csv(
        event_path,
        index=False,
    )

    snapshot.to_csv(
        inventory_path,
        index=False,
    )

    if supplier_routes is not None:
        from types import SimpleNamespace
        cost_result = SimpleNamespace(summary=pd.DataFrame([{
            'Scenario':scenario,'TLC_Status':'NOT_READY','Total_Logistics_Cost':None,
            'Known_Provisional_Logistics_Cost_Subtotal':None,'TLC_Blockers':'DIRECT_HUB_COST_EVIDENCE_REQUIRED',
            'Supplier_Inbound_Status':'NOT_READY','Supplier_Inbound_Transportation_Cost':None,
            'Scenario_Comparable_Status':'NOT_READY','Scenario_Comparable_Logistics_Cost':None}]),detail=pd.DataFrame())
    else:
        cost_result = build_cost_summary(
            scenario=scenario,
            events=events,
            inventory_snapshot=snapshot,
            product_master=product_master,
            route_master=route_master,
            operating_cost_reference=(
                operating_cost_reference
            ),
            assumption_register=(
                assumption_register
            ),
            inbound_cost_reference=(
                inbound_cost_reference
            ),
            two_go_rates=two_go_rates,
            two_go_land_map=two_go_land_map,
            two_go_port_cluster_map=two_go_port_cluster_map,
            shipping_weights=shipping_weights,
            allow_provisional_customer_transport=(
                allow_provisional_customer_transport
            ),
        )
    cost_summary = (
        cost_result.summary
    )
    cost_detail = (
        cost_result.detail
    )

    cost_summary_path = (
        out_dir
        / "SIM_COST_SUMMARY.csv"
    )

    cost_detail_path = (
        out_dir
        / "SIM_COST_DETAIL.csv"
    )

    cost_summary.to_csv(
        cost_summary_path,
        index=False,
    )

    cost_detail.to_csv(
        cost_detail_path,
        index=False,
    )

    kpi_summary = build_kpi_summary(
        events,
        scenario=scenario,
        inventory_snapshot=snapshot,
        cost_summary=cost_summary,
        resource_summary=None,
    )

    kpi_path = (
        out_dir
        / "SIM_KPI_SUMMARY.csv"
    )

    kpi_summary.to_csv(
        kpi_path,
        index=False,
    )

    requested_qty = _event_quantity(
        events,
        "DEMAND_ARRIVAL",
        "Requested_Qty",
    )

    fulfilled_qty = _event_quantity(
        events,
        "FULFILLMENT",
        "Fulfilled_Qty",
    )

    unfulfilled_qty = _event_quantity(
        events,
        "STOCKOUT",
        "Unfulfilled_Qty",
    )

    return {
        "Scenario": scenario,
        "Simulation_Horizon_Days": float(sim.simulation_horizon_days),
        "Completion_Event_Last_Day": (
            float(pd.to_numeric(events["Simulation_Day"], errors="raise").max())
            if not events.empty and "Simulation_Day" in events.columns else None
        ),
        "Random_Seed": int(random_seed),
        "Demand_Workload_SHA256": workload_hash,
        "Event_Rows": int(len(events)),
        "Final_Inventory_Rows": int(
            len(snapshot)
        ),
        "Demand_Events": _event_count(
            events,
            "DEMAND_ARRIVAL",
        ),
        "Requested_Qty": requested_qty,
        "Fulfilled_Qty_Immediate": fulfilled_qty,
        "Unfulfilled_Qty_At_Demand": unfulfilled_qty,
        "Raw_Stockout_Records": _event_count(
            events,
            "STOCKOUT",
        ),
        "Fallback_Routing_Events": _event_count(
            events,
            "FALLBACK_ROUTING",
        ),
        "Inventory_Review_Events": _event_count(
            events,
            "INVENTORY_REVIEW",
        ),
        "Supplier_Replenishment_Orders": _event_count(
            events,
            "REPLENISHMENT_ORDER",
        ),
        "Supplier_Replenishment_Receipts": _event_count(
            events,
            "REPLENISHMENT_RECEIPT",
        ),
        "Stock_Transfer_Dispatches": _event_count(
            events,
            "STOCK_TRANSFER_DISPATCH",
        ),
        "Stock_Transfer_Receipts": _event_count(
            events,
            "STOCK_TRANSFER_RECEIPT",
        ),
        "Transfer_Backorder_Events": _event_count(
            events,
            "TRANSFER_BACKORDER",
        ),
        "Backorder_Fulfillment_Events": _event_count(
            events,
            "BACKORDER_FULFILLMENT",
        ),
        "Delivery_Completed_Events": _event_count(
            events,
            "DELIVERY_COMPLETED",
        ),
        "Customer_Delivery_Qty": _event_quantity(
            events,
            "DELIVERY_COMPLETED",
            "Quantity",
        ),
        "KPI_Ready_Count": int(
            kpi_summary[
                "Status"
            ].eq("READY").sum()
        ),
        "KPI_Not_Ready_Count": int(
            kpi_summary[
                "Status"
            ].eq("NOT_READY").sum()
        ),
        "Event_Log": str(event_path),
        "Final_Inventory": str(
            inventory_path
        ),
        "Cost_Summary": str(
            cost_summary_path
        ),
        "Cost_Detail": str(
            cost_detail_path
        ),
        "TLC_Status": str(
            cost_summary.iloc[0][
                "TLC_Status"
            ]
        ),
        "Known_Provisional_Logistics_Cost_Subtotal": (
            pd.to_numeric(
                pd.Series(
                    [
                        cost_summary.iloc[0][
                            "Known_Provisional_Logistics_Cost_Subtotal"
                        ]
                    ]
                ),
                errors="coerce",
            ).iloc[0]
        ),
        "KPI_Summary": str(
            kpi_path
        ),
        "_EVENT_FRAME": events,
        "_KPI_FRAME": kpi_summary,
        "_COST_FRAME": cost_summary,
        "_COST_DETAIL_FRAME": cost_detail,
    }

def run_one(*args, context=None, supplier_routes=None, **kwargs):
    if context is None:
        if supplier_routes is not None:
            raise SimulationInputError("Direct governed routes require a versioned run context")
        return _legacy_run_one(*args, **kwargs)
    return _run_governed_one(context=context, supplier_routes=supplier_routes, **kwargs)


def main():
    """The public CLI may only enter the approval-bound isolated worker."""
    from services.staging_worker import main as staging_main
    return staging_main()


if __name__ == "__main__":
    main()
