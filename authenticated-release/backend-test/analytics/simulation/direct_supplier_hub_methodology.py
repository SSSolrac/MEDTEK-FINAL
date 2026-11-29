"""Read-only methodology checks for isolated evaluations; no runner or scoring."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

import pandas as pd

from analytics.simulation.direct_supplier_hub_contract import _text
from analytics.simulation.direct_supplier_hub_engine import (
    DirectHubInputError, TRUE, _equal, _keys, _quantity, _require, _schema,
)
from analytics.simulation.engine import (
    MedTekSimulation, QTY_EPS, MEDTEK_AIR_LAND_MIN_DAYS, MEDTEK_AIR_LAND_MAX_DAYS,
    MEDTEK_SEA_MIN_DAYS, MEDTEK_SEA_MAX_DAYS,
)
from analytics.simulation.kpi import _logical_customer_orders
from analytics.simulation.validation import ValidationCheck

FIXED_ROUTES = "EXPLICIT_APPROVED_ROUTES"
CLIENT_RANGES = "LEGACY_CLIENT_RANGES"
RULE_COLUMNS = ("Movement_Class", "Transport_Mode", "Min_Lead_Time_Days", "Max_Lead_Time_Days",
                "Expected_Lead_Time_Days", "Distribution", "Source", "Status", "Direct_Model_Use_Flag")
PAIR_POLICY_COLUMNS = ("Inventory_State_Scope_Approval_Reference", "Opening_Inventory_Approval_Reference",
                       "Replenishment_Plan_Approval_Reference", "Random_Streams_Policy", "Evidence_Source",
                       "Approval_Status", "Approval_Reference", "Approved_By")


def validated_customer_rules(rules: pd.DataFrame):
    """Require actual supplied client ranges. Never use runtime rule defaults."""
    _require(isinstance(rules, pd.DataFrame), "CLIENT_RULES_REQUIRED", "Supply client lead-time evidence explicitly.")
    _schema(rules, RULE_COLUMNS, "CLIENT_RULES")
    customer = rules[rules.Movement_Class.isin(["MANILA_TO_CUSTOMER", "SATELLITE_TO_CUSTOMER"])].copy()
    _keys(customer, ["Movement_Class", "Transport_Mode"], "CLIENT_RULES")
    required = {(movement, mode) for movement in ["MANILA_TO_CUSTOMER", "SATELLITE_TO_CUSTOMER"] for mode in ["AIR", "LAND", "SEA"]}
    _require(set(zip(customer.Movement_Class, customer.Transport_Mode)) == required,
             "CLIENT_RULE_COVERAGE", "Both customer movements need supplied AIR/LAND/SEA rules; no inferred fallback.")
    for row in customer.itertuples():
        low, high = ((MEDTEK_SEA_MIN_DAYS, MEDTEK_SEA_MAX_DAYS) if row.Transport_Mode == "SEA"
                     else (MEDTEK_AIR_LAND_MIN_DAYS, MEDTEK_AIR_LAND_MAX_DAYS))
        values = [_quantity(getattr(row, field), "CLIENT_RULE_VALUE", positive=True)
                  for field in ["Min_Lead_Time_Days", "Max_Lead_Time_Days", "Expected_Lead_Time_Days"]]
        _require(all(_equal(actual, expected) for actual, expected in zip(values, [low, high, (low + high) / 2.])),
                 "CLIENT_RULE_ALIGNMENT", "Changed ranges require separate methodology approval, not automatic alignment.")
        _require(row.Distribution == "UNIFORM" and row.Source == "MEDTEK_PROVIDED"
                 and row.Status == "CLIENT_PROVIDED" and _text(row.Direct_Model_Use_Flag).upper() in TRUE,
                 "CLIENT_RULE_EVIDENCE", "Existing client ranges require their source, status, distribution and direct-use evidence.")
    return MedTekSimulation._prepare_client_lead_time_rules(customer)


def rules_fingerprint(prepared_rules):
    rows = [(movement, mode, rule) for (movement, mode), rule in sorted(prepared_rules.items())
            if movement in {"MANILA_TO_CUSTOMER", "SATELLITE_TO_CUSTOMER"}]
    return hashlib.sha256(json.dumps(rows, sort_keys=True, allow_nan=False).encode()).hexdigest()


def canonical_workload(demand, *, quantity_epsilon=QTY_EPS):
    columns = ("Product_ID", "Region", "Forecast_Week", "Regional_Forecast_Qty", "Simulation_Eligible_Flag")
    _schema(demand, columns, "COMPARISON_DEMAND")
    frame = demand[list(columns)].copy()
    for field in ["Product_ID", "Region"]:
        frame[field] = frame[field].map(_text)
    dates = pd.to_datetime(frame.Forecast_Week, errors="coerce", format="mixed")
    _require(dates.notna().all() and dates.eq(dates.dt.normalize()).all(), "COMPARISON_DEMAND_DATES", "Valid unshifted forecast dates required.")
    frame["Forecast_Week"] = dates.dt.strftime("%Y-%m-%d")
    _keys(frame, ["Product_ID", "Region", "Forecast_Week"], "COMPARISON_DEMAND")
    _require(frame.Simulation_Eligible_Flag.map(lambda value: _text(value).upper() in TRUE).all(),
             "COMPARISON_DEMAND_ELIGIBILITY", "Compare the same already eligible workload; no hidden filtering.")
    frame["Regional_Forecast_Qty"] = frame.Regional_Forecast_Qty.map(lambda value: _quantity(value, "COMPARISON_DEMAND_QUANTITY"))
    # Existing KPI/order grain excludes numerical dust. Zero endpoints are
    # separately blocked by Phase 2C before any evaluation can occur.
    return frame[frame.Regional_Forecast_Qty.gt(quantity_epsilon)].drop(columns="Simulation_Eligible_Flag").sort_values(
        ["Forecast_Week", "Product_ID", "Region"]).reset_index(drop=True)


def workload_fingerprint(demand, *, quantity_epsilon=QTY_EPS):
    frame = canonical_workload(demand, quantity_epsilon=quantity_epsilon)
    frame["Regional_Forecast_Qty"] = frame.Regional_Forecast_Qty.map(float.hex)
    return hashlib.sha256(frame.to_json(orient="records").encode()).hexdigest()


@dataclass(frozen=True)
class MethodologyComparison:
    report: pd.DataFrame

    @property
    def status(self):
        return "NOT_READY" if self.report.Status.eq("FAIL").any() else "ALIGNED_FOR_ISOLATED_EVALUATION"

    @property
    def production_status(self):
        return "NOT_READY"


def validate_methodology_pair(central_simulation: MedTekSimulation, direct_result, *, comparison_policy: pd.DataFrame, capstone_basis: str | None = None):
    """Inspect already evaluated objects only; never execute simulations.

    Approval of different inventory state sets/opening buffers/replenishment plans
    is explicit. Equal stock is not invented to manufacture a favorable result.
    """
    checks = []

    def check(code, passed, details):
        checks.append(ValidationCheck(code, "ISOLATED_METHODOLOGY", "BLOCKER", "PASS" if passed else "FAIL", details).as_dict())

    try:
        _require(isinstance(comparison_policy, pd.DataFrame), "COMPARISON_POLICY_REQUIRED", "Explicit comparison approval is required.")
        _schema(comparison_policy, PAIR_POLICY_COLUMNS, "COMPARISON_POLICY")
        _require(len(comparison_policy) == 1, "COMPARISON_POLICY_ROW", "Exactly one comparison approval required.")
        policy = comparison_policy.iloc[0].map(_text)
        documented = capstone_basis == "CAPSTONE_SCOPE_CLARIFICATION_2026_10_19" and policy.Approval_Status == "DOCUMENTED_POLICY_REUSE"
        documented = documented and all(policy[field] for field in PAIR_POLICY_COLUMNS if field not in {"Approved_By"})
        check("COMPARISON_DOCUMENTED_BASIS" if documented else "COMPARISON_APPROVAL", documented or (policy.Approval_Status == "APPROVED" and all(policy[field] for field in PAIR_POLICY_COLUMNS)),
              "Approval must cover actual topology-specific state sets, opening stock and replenishment plans.")
        check("RANDOM_STREAM_POLICY", policy.Random_Streams_Policy == "INDEPENDENT_STREAMS_SAME_DISTRIBUTION",
              "Shared distributions are required; identical draws are not promised because release order and FIFO fragmentation differ. Replicated-run design needs approval.")
        check("CENTRAL_SCENARIO", central_simulation.scenario == "CENTRALIZED", "Baseline must be the unmodified centralized engine.")
        metadata = direct_result.methodology_evidence
        epsilon = central_simulation.quantity_epsilon
        check("SAME_QUANTITY_ACCOUNTING", epsilon == metadata.get('Quantity_Epsilon', QTY_EPS),
              "Both scenarios must use the same positive-quantity accounting semantics.")
        check("SAME_WORKLOAD", workload_fingerprint(central_simulation.demand, quantity_epsilon=epsilon) == metadata.get("Demand_Workload_SHA256"),
              "Product x Region x Week quantities must match exactly after existing material-demand treatment.")
        check("SAME_HORIZON", _equal(central_simulation.simulation_horizon_days, metadata.get("Simulation_Horizon_Days", -1))
              and central_simulation.start_date.isoformat() == metadata.get("Start_Date"), "Same demand origin and last-week-plus-seven-day inventory horizon required.")
        check("SAME_DELIVERY_METHOD", metadata.get("Delivery_Method") == CLIENT_RANGES,
              "Fixed direct-route durations are not comparable to the established sampled-range baseline without separate paired-method approval.")
        check("SAME_CLIENT_RULES", bool(central_simulation._lead_time_rules)
              and rules_fingerprint(central_simulation._lead_time_rules) == metadata.get("Customer_Rules_SHA256"),
              "Both sides require the same explicit client customer rules; runtime fallback is insufficient evidence.")
        check("SAME_PARTIAL_FILL", central_simulation.allow_partial_fulfillment == metadata.get("Allow_Partial_Fulfillment"),
              "Immediate partial-fill flags must match. Existing partial FIFO recovery is retained.")
        check("SAME_BACKORDER_RULE", central_simulation.backorder_allowed and metadata.get("Backorder_Policy") == "FIFO",
              "Both sides must retain original demand identities and FIFO backorders; lost sales are outside this comparison.")
        check("SAME_EVENT_PRIORITY", metadata.get("Same_Day_Event_Priority") == "RECEIPTS_BEFORE_DEMAND",
              "Align to the legacy planned-receipt-before-demand rule; no date shifts or epsilon delays.")
        workload = canonical_workload(central_simulation.demand, quantity_epsilon=epsilon)
        expected = workload.set_index(["Product_ID", "Region", "Forecast_Week"]).Regional_Forecast_Qty.sort_index()
        completion_scopes = []
        for label, events in [("CENTRAL", central_simulation.logger.to_frame()), ("DIRECT", direct_result.events)]:
            _schema(events, ("Event_Type", "Product_ID", "Region", "Event_Date", "Simulation_Day", "Quantity", "Order_ID", "Hub_ID", "Requested_Qty"), f"{label}_EVENTS")
            arrivals = events[events.Event_Type.eq("DEMAND_ARRIVAL")].copy()
            _keys(arrivals, ["Order_ID", "Hub_ID"], f"{label}_ARRIVALS")
            actual = arrivals.groupby(["Product_ID", "Region", "Event_Date"]).Quantity.sum().sort_index()
            check(f"{label}_DEMAND_CONSERVATION", actual.index.tolist() == expected.index.tolist()
                  and all(_equal(a, b) for a, b in zip(actual, expected)), "No missing, duplicated or period-shifted customer demand.")
            logical = _logical_customer_orders(events)
            completed_count = int(logical.In_Full_Flag.sum()) if not logical.empty else 0
            completion_scopes.append(completed_count == len(logical) and len(logical) > 0)
            check(f"{label}_COMPLETION_SCOPE_EVIDENCE", True,
                  f"Logical orders={len(logical)}; fully delivered={completed_count}; unfinished={len(logical) - completed_count}. Lead time is conditional on completion; OTIF retains all logical orders.")
            check(f"{label}_ORDER_DENOMINATOR", len(logical) == len(expected),
                  "One logical order per original material Product/Region/Week, recombining split hubs.")
            check(f"{label}_TIMESTAMPS", all(_equal(day, (pd.Timestamp(date) - central_simulation.start_date).days)
                  for day, date in zip(arrivals.Simulation_Day, arrivals.Event_Date)), "Demand timestamps must retain their original week and common day origin.")
            deliveries = events[events.Event_Type.eq("DELIVERY_COMPLETED")]
            timing_valid = True
            if not deliveries.empty:
                _schema(deliveries, ("Demand_Day", "Release_Day", "Transit_Time_Days", "Delivery_Lead_Time_Days",
                                     "On_Time_Threshold_Days", "On_Time_Flag", "Movement_Class", "Transport_Mode"), f"{label}_DELIVERY")
                demand_days = arrivals.groupby("Order_ID").Simulation_Day.min().to_dict()
                for row in deliveries.itertuples():
                    rule = central_simulation._lead_time_rules.get((row.Movement_Class, row.Transport_Mode))
                    timing_valid = timing_valid and rule is not None
                    if rule is None:
                        continue
                    timing_valid = timing_valid and (
                        row.Order_ID in demand_days and _equal(row.Demand_Day, demand_days[row.Order_ID])
                        and row.Release_Day >= row.Demand_Day
                        and _equal(row.Simulation_Day, row.Release_Day + row.Transit_Time_Days)
                        and _equal(row.Delivery_Lead_Time_Days, row.Simulation_Day - row.Demand_Day)
                        and rule["min"] <= row.Transit_Time_Days <= rule["max"]
                        and _equal(row.On_Time_Threshold_Days, rule["max"])
                        and (_text(row.On_Time_Flag).upper() in TRUE) == (row.Delivery_Lead_Time_Days <= rule["max"] + QTY_EPS))
            check(f"{label}_DELIVERY_ACCOUNTING", timing_valid,
                  "Transit, waiting, original-demand lead time and upper-bound OTIF deadlines use the same established definitions. No deliveries is not a zero-day lead time.")
        check("INVENTORY_STATE_DENOMINATORS", direct_result.inventory.Availability_Tracked_Days.eq(central_simulation.simulation_horizon_days).all()
              and all(_equal(state.availability_tracked_days, central_simulation.simulation_horizon_days) for state in central_simulation.inventory.values()),
              f"Same tracked days per approved state; central states={len(central_simulation.inventory)}, direct states={len(direct_result.inventory)}. Topology-specific counts require the supplied approval.")
        check("UNMET_ORDER_TREATMENT", all(completion_scopes),
              "The current direct workflow supports complete-supply drain only. If either side has unfinished orders, terminal-scope compatibility is NOT established. Do not force fulfillment or change KPI denominators; validate explicit terminal ledgers and obtain policy approval first.")
    except DirectHubInputError as error:
        checks.extend(error.report.to_dict(orient="records"))
    return MethodologyComparison(pd.DataFrame(checks))
