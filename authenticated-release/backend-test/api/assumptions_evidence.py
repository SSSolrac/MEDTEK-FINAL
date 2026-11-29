"""Read-only evidence projection; current files never become historical run inputs."""
import csv
import math
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

from database.models import (
    CostResult, ForecastDemandAllocation, ForecastRun, KPIResult, ScenarioResult,
)

CONFIG_DIRECTORY = Path(__file__).resolve().parents[1] / "data/outputs/simulation_inputs"


def configuration_directory():
    return CONFIG_DIRECTORY


def readiness(status, provisional=False):
    status = (status or "").strip().upper()
    if status.startswith("NOT_READY"):
        return "NOT_READY"
    if status.startswith(("PROVISIONAL", "READY_PROVISIONAL")):
        return "PROVISIONAL"
    if status.startswith("READY"):
        return "PROVISIONAL" if provisional else "READY"
    if status in {"CLIENT_PROVIDED", "LOCKED", "DERIVED_CLIENT_RULE", "METHODOLOGY_LOCKED", "APPROVED"}:
        return "READY"
    if status == "MODEL_DESIGN_PROXY":
        return "PROVISIONAL"
    return "NOT_READY"


def number(value):
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


def flag(value):
    return {"true": True, "false": False}.get(str(value).strip().lower())


def text(value):
    return value if value not in (None, "") else None


def scenario_name(value):
    return {"CENTRALIZED": "Centralized", "DECENTRALIZED": "Decentralized"}.get(value)


def read_reference(directory, filename, required):
    try:
        with (directory / filename).open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not required.issubset(reader.fieldnames or []):
                return [], "INVALID"
            rows = list(reader)
            return (rows, "AVAILABLE") if rows else ([], "UNAVAILABLE")
    except FileNotFoundError:
        return [], "UNAVAILABLE"
    except (OSError, UnicodeError, csv.Error):
        return [], "INVALID"


def _legacy_cost_amount(value):
    """Match the original two-decimal cost ORM presentation."""
    if value is None:
        return None
    return float(
        Decimal(str(value)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_EVEN,
        )
    )


def build_assumptions(db, run, directory):
    sources, assumptions, networks = [], [], []

    def source(identifier, name, scope, availability="AVAILABLE"):
        sources.append({"id": identifier, "name": name, "availability": availability,
                        "evidenceScope": scope, "runBinding": scope == "STORED_RUN"})

    def add(identifier, parameter, value, unit, scenario, source_id, raw_status,
            group, notes=None, applied=None, state=None):
        assumptions.append({"id": identifier, "parameter": parameter, "value": value,
                            "unit": unit, "scenario": scenario, "sourceId": source_id,
                            "rawStatus": raw_status, "readiness": state or readiness(raw_status),
                            "applied": applied, "notes": notes, "group": group})

    source("stored-run", "simulation_runs metadata", "STORED_RUN")
    for field, label, unit in [
        ("random_seed", "Simulation seed", None),
        ("simulation_horizon_days", "Simulation horizon", "days"),
        ("workload_hash", "Simulation workload hash", None),
        ("created_at", "Simulation created timestamp", None),
        ("started_at", "Simulation started timestamp", None),
        ("completed_at", "Simulation completed timestamp", None),
    ]:
        value = getattr(run, field)
        if field == "simulation_horizon_days" and value is not None:
            value = float(value)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        add(field, label, value, unit, None, "stored-run", run.status, "STORED_RUN_PARAMETERS",
            state=readiness(run.status) if value is not None else "NOT_READY")

    forecast = db.get(ForecastRun, run.forecast_run_id) if run.forecast_run_id is not None else None
    source("linked-forecast", "Linked forecast_runs / forecast_demand_allocations", "STORED_RUN",
           "AVAILABLE" if forecast is not None else "UNAVAILABLE")
    for field, label in [("forecast_frequency", "Forecast frequency"), ("model_type", "Forecast methodology")]:
        value = getattr(forecast, field, None)
        notes = None
        if field == "model_type" and value == "SARIMA_ES_SELECTION":
            notes = "Stored method code: SARIMA_ES_SELECTION. Methods apply at PRODUCT × WEEK level."
            value = "SARIMA / Exponential Smoothing"
        add(field, label, value, None, None, "linked-forecast", getattr(forecast, "status", None),
            "METHODOLOGY", notes=notes, state=readiness(getattr(forecast, "status", None)) if value is not None else "NOT_READY")
    allocated = forecast is not None and db.query(ForecastDemandAllocation.forecast_allocation_id).filter(
        ForecastDemandAllocation.forecast_run_id == forecast.forecast_run_id,
        ForecastDemandAllocation.historical_region_share.isnot(None),
    ).first() is not None
    add("regional-allocation", "Regional demand methodology",
        "Historical regional-share allocation" if allocated else None, None, None,
        "linked-forecast", getattr(forecast, "status", None), "METHODOLOGY",
        notes=("Regional demand is a historical-share allocation of product-week forecasts, "
               "not a regional SARIMA/ES forecast.") if allocated else None,
        state=readiness(getattr(forecast, "status", None)) if allocated else "NOT_READY")

    # Availability records a readable file, never approval or historical attribution.
    references = {}
    specifications = [
        ("assumption-register", "SIM_ASSUMPTION_REGISTER.csv", {"Parameter", "Value", "Unit", "Status", "Applied_Flag", "Notes"}),
        ("lead-times", "SIM_CLIENT_LEAD_TIME_RULES.csv", {"Movement_Class", "Transport_Mode", "Min_Lead_Time_Days", "Max_Lead_Time_Days", "Status", "Direct_Model_Use_Flag", "Notes"}),
        ("scenario-config", "SIM_SCENARIO_CONFIG.csv", {"Scenario", "Network_Flow", "Inventory_Policy", "Manila_Fallback", "Satellite_Stocking_Rule"}),
        ("hub-map", "SIM_HUB_REGION_MAP.csv", {"Scenario", "Region", "Primary_Hub", "Allocation_Share", "Fallback_Hub", "Active_Flag", "Mapping_Status", "Notes"}),
        ("inventory-policy", "SIM_INVENTORY_POLICY.csv", {"Scenario", "Policy_Type", "Replenishment_Source", "Policy_Status", "Required_Policy_Flag", "Notes"}),
    ]
    for identifier, filename, required in specifications:
        rows, availability = read_reference(directory, filename, required)
        references[identifier] = rows
        source(identifier, filename, "CURRENT_CONFIGURATION", availability)
        if not rows:
            add(f"missing:{identifier}", filename, None, None, None, identifier, None,
                "NETWORK_CONFIGURATION", notes="Current configuration evidence not supplied or invalid.", state="NOT_READY")
    for identifier in ["assumption-register", "lead-times"]:
        original = next(item for item in sources if item["id"] == identifier)
        source(identifier + "-supporting", original["name"], "SUPPORTING_REFERENCE", original["availability"])

    for row in references["assumption-register"]:
        parameter, unit = text(row.get("Parameter")), text(row.get("Unit"))
        raw = text(row.get("Status"))
        applied = flag(row.get("Applied_Flag"))
        if unit == "BOOLEAN":
            value = flag(row.get("Value"))
        elif unit == "TIME_GRAIN":
            value = text(row.get("Value"))
        else:
            value = number(row.get("Value"))
        notes = text(row.get("Notes"))
        if parameter == "Fast_Moving_Min_Active_Months":
            # Neutral public projection; source files and provenance remain untouched.
            unit = "ACTIVE_MONTHS"
            notes = "Model proxy using distinct active sales months; a client-supplied numeric cutoff or exact item list is not supplied."
        supporting = parameter in {"Supplier_to_Satellite_Lead_Time_Days", "Target_Service_Level", "Z_Value"}
        if supporting:
            applied = False
        if parameter in {"Target_Service_Level", "Z_Value"}:
            notes = (notes or "") + " Unapplied supporting reference, not an approved MedTek target."
        group = "METHODOLOGY" if parameter in {"Forecast_Frequency", "Same_Forecast_Workload_Both_Scenarios"} else "NETWORK_CONFIGURATION"
        if parameter == "Holding_Cost_Rate_Annual":
            group = "UNRESOLVED_INPUTS"
        elif parameter == "Forwarder_Brokerage_Direct_TLC_Use":
            group = "COST_READINESS"
        add(f"register:{parameter}", parameter, value, unit, None,
            "assumption-register-supporting" if supporting else "assumption-register", raw, group,
            notes=notes, applied=applied, state=readiness(raw) if value is not None and not supporting else "NOT_READY")

    for row in references["lead-times"]:
        movement, mode = text(row.get("Movement_Class")), text(row.get("Transport_Mode"))
        minimum, maximum = number(row.get("Min_Lead_Time_Days")), number(row.get("Max_Lead_Time_Days"))
        supporting = movement == "SUPPLIER_TO_SATELLITE"
        add(f"lead:{movement}:{mode}", f"{movement} · {mode}",
            {"min": minimum, "max": maximum} if minimum is not None or maximum is not None else None,
            "days", None, "lead-times-supporting" if supporting else "lead-times",
            text(row.get("Status")), "NETWORK_CONFIGURATION", notes=text(row.get("Notes")),
            applied=False if supporting else flag(row.get("Direct_Model_Use_Flag")),
            state="NOT_READY" if supporting or minimum is None or maximum is None else readiness(row.get("Status")))

    for row in references["scenario-config"]:
        scenario = scenario_name(row.get("Scenario"))
        if scenario is None:
            continue
        mappings = [{"region": text(item.get("Region")), "hub": text(item.get("Primary_Hub")),
                     "share": number(item.get("Allocation_Share")), "fallbackHub": text(item.get("Fallback_Hub")),
                     "rawStatus": text(item.get("Mapping_Status")), "notes": text(item.get("Notes")),
                     "sourceId": "hub-map"}
                    for item in references["hub-map"]
                    if item.get("Scenario") == row.get("Scenario") and flag(item.get("Active_Flag")) is True]
        # Display only recognized supported topology; never adopt a new direct route by accident.
        raw_flow = text(row.get("Network_Flow"))
        flow = {
            "SUPPLIER->MANILA->CUSTOMER": "Supplier → Manila → Customer",
            "SUPPLIER->MANILA->SATELLITE->CUSTOMER;MANILA_FALLBACK_FOR_NON_STOCKED_PRODUCTS":
                "Supplier → Manila → Regional Hub → Customer",
        }.get(raw_flow)
        networks.append({"scenario": scenario, "flow": flow, "rawFlow": raw_flow,
                         "hubs": sorted({item["hub"] for item in mappings if item["hub"]}), "mappings": mappings,
                         "fallbackRules": ["Manila also serves applicable demand; non-stocked satellite products fall back to Manila."]
                             if flag(row.get("Manila_Fallback")) is True else [],
                         "sourceId": "scenario-config", "evidenceScope": "CURRENT_CONFIGURATION", "runBinding": False})
        for field, label in [("Inventory_Policy", "Inventory/replenishment policy"), ("Satellite_Stocking_Rule", "Satellite eligibility policy")]:
            value = text(row.get(field))
            add(f"config:{scenario}:{field}", label, value, None, scenario, "scenario-config", None,
                "NETWORK_CONFIGURATION", state="READY" if value is not None else "NOT_READY",
                notes="Current configuration reference; historical input binding is not established by this endpoint.")

    policies = sorted({(row.get("Scenario"), row.get("Policy_Type"), row.get("Replenishment_Source"),
                        row.get("Policy_Status"), row.get("Notes")) for row in references["inventory-policy"]
                       if flag(row.get("Required_Policy_Flag")) is True}, key=str)
    for i, (scenario, policy, replenishment, raw, notes) in enumerate(policies):
        add(f"policy:{i}", "Inventory initialization / replenishment reference", text(policy), None,
            scenario_name(scenario), "inventory-policy", text(raw), "NETWORK_CONFIGURATION",
            notes=f"Replenishment source: {replenishment or 'Not supplied'}. {notes or 'Not supplied'}",
            applied=None)

    costs = db.query(CostResult, ScenarioResult.scenario_name).join(ScenarioResult).filter(
        ScenarioResult.simulation_run_id == run.simulation_run_id,
    ).order_by(ScenarioResult.scenario_name, CostResult.cost_code).all()
    resources = db.query(KPIResult, ScenarioResult.scenario_name).join(ScenarioResult).filter(
        ScenarioResult.simulation_run_id == run.simulation_run_id, KPIResult.kpi_code == "RESOURCE_UTILIZATION",
    ).order_by(ScenarioResult.scenario_name).all()
    source("stored-costs", "Stored cost_results readiness and blockers", "STORED_RUN", "AVAILABLE" if costs else "UNAVAILABLE")
    source("stored-resource", "Stored Resource Utilization KPI evidence", "STORED_RUN", "AVAILABLE" if resources else "UNAVAILABLE")
    blockers, cost_notes, tlc_states = [], [], []
    for cost, scenario in costs:
        name = scenario_name(scenario)
        state = readiness(cost.status, cost.provisional_flag)
        add(f"cost:{cost.cost_result_id}", cost.cost_name, _legacy_cost_amount(cost.amount),
            cost.currency, name, "stored-costs", cost.status, "COST_READINESS", notes=cost.notes, state=state)
        if cost.cost_code == "TOTAL_LOGISTICS_COST":
            tlc_states.append(state)
            if cost.blocker_message:
                blockers.append({"scenario": name, "text": cost.blocker_message})
                for marker, label in [("positive unit cost", "Positive unit costs affecting holding cost"),
                                      ("employee operating cost", "Manila/HQ employee operating-cost baseline")]:
                    if marker in cost.blocker_message and state != "READY":
                        add(f"unresolved:{cost.cost_result_id}:{marker}", label, None, None, name,
                            "stored-costs", cost.status, "UNRESOLVED_INPUTS", notes=cost.blocker_message, state="NOT_READY")
            if cost.notes:
                cost_notes.append({"scenario": name, "text": cost.notes})
        if cost.cost_code == "SUPPLIER_INBOUND_TRANSPORT" and state != "READY":
            add(f"supplier-cost:{cost.cost_result_id}", "Supplier → Manila direct transportation cost", None,
                cost.currency, name, "stored-costs", cost.status, "UNRESOLVED_INPUTS", notes=cost.notes, state="NOT_READY")
        if cost.cost_code == "CUSTOMER_DELIVERY_TRANSPORT" and "NEEDS_APPROVAL" in (cost.status or ""):
            add(f"delivery-approval:{cost.cost_result_id}", "Customer-delivery cost model approval", None, None,
                name, "stored-costs", cost.status, "UNRESOLVED_INPUTS", state="NOT_READY",
                notes="Approval remains unresolved; the stored component remains PROVISIONAL. " + (cost.notes or ""))
    for kpi, scenario in resources:
        add(f"resource:{kpi.kpi_result_id}", "Resource Utilization capacity denominator", None, None,
            scenario_name(scenario), "stored-resource", kpi.status, "UNRESOLVED_INPUTS", state="NOT_READY",
            notes=kpi.notes)
    cost_status = "NOT_READY" if not tlc_states or "NOT_READY" in tlc_states else "PROVISIONAL" if "PROVISIONAL" in tlc_states else "READY"
    return {"context": {"simulationRunId": run.simulation_run_id, "forecastRunId": run.forecast_run_id},
            "sources": sources, "assumptions": assumptions, "networks": networks,
            "costEvidence": {"status": cost_status, "blockers": blockers, "notes": cost_notes}}
