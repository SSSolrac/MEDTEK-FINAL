"""Inactive Phase 2B supplier event component, for explicit isolated evaluation.

No production runner registration, file I/O, automatic ordering policy, customer
delivery, freight arithmetic or KPI readiness. Existing engines are unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math

import pandas as pd
import simpy

from analytics.simulation.direct_supplier_hub_contract import (
    SCENARIO_ID, TOPOLOGY, LANE_COLUMNS, _ids, _number, _text,
    validate_direct_supplier_hub_contract,
)
from analytics.simulation.engine import EventLogger, SimulationInputError
from analytics.simulation.validation import APPROVED_REGIONS, ValidationCheck, blockers


DEMAND_COLUMNS = ("Product_ID", "Region", "Forecast_Week", "Regional_Forecast_Qty", "Simulation_Eligible_Flag")
MAPPING_COLUMNS = ("Scenario", "Region", "Primary_Hub", "Allocation_Share", "Active_Flag", "Mapping_Status")
ORDER_COLUMNS = ("Supplier_Order_ID", "Requirement_ID", "Lane_ID", "Quantity", "Order_Day")
OPENING_COLUMNS = ("Product_ID", "Hub_ID", "Initial_Inventory", "Initial_On_Order", "Initial_Backorder")
COVERAGE_COLUMNS = ("Requirement_ID", "Opening_Coverage_Qty")
EVIDENCE_COLUMNS = (
    "Plan_Evidence_Source", "Opening_Evidence_Source", "Coverage_Evidence_Source",
    "Approval_Status", "Approval_Reference", "Approved_By", "Approval_Scope_Reference",
)
REQUIREMENT_COLUMNS = ("Requirement_ID", "Product_ID", "Region", "Forecast_Week", "Receiving_Hub", "Required_Qty")
TRUE = {"TRUE", "1", "1.0", "YES", "Y", "T"}
FALSE = {"FALSE", "0", "0.0", "NO", "N", "F"}


class DirectHubInputError(SimulationInputError):
    def __init__(self, report: pd.DataFrame):
        self.report = report.copy(deep=True)
        failures = blockers(report)
        self._message = "Direct supplier-to-hub blocked: " + " | ".join(
            f"{row.Check_ID}: {row.Details}" for row in failures.itertuples())
        # SimPy reconstructs process exceptions from .args. Keep the structured
        # report cloneable so runtime blockers retain their original check IDs.
        super().__init__(self.report)

    def __str__(self):
        return self._message


def _require(condition: bool, code: str, details: str) -> None:
    if not condition:
        raise DirectHubInputError(pd.DataFrame([ValidationCheck(
            code, "DIRECT_SUPPLIER_HUB_ENGINE", "BLOCKER", "FAIL", details,
        ).as_dict()]))


def _schema(frame: pd.DataFrame, columns: tuple[str, ...], label: str) -> None:
    _require(frame.columns.is_unique, f"{label}_DUPLICATE_COLUMNS", "Column names must be unique.")
    missing = sorted(set(columns) - set(frame.columns))
    _require(not missing, f"{label}_COLUMNS", "Missing columns: " + ", ".join(missing))


def _keys(frame: pd.DataFrame, columns: list[str], label: str) -> None:
    keys = frame[columns].map(_text)
    _require(not keys.eq("").any().any() and not keys.duplicated().any(),
             f"{label}_KEYS", "Keys must be nonblank and unique: " + ", ".join(columns))


def _quantity(value: object, code: str, *, positive: bool = False) -> float:
    number = _number(value)
    _require(number is not None and (number > 0 if positive else number >= 0), code,
             "An explicit finite positive quantity is required." if positive else "An explicit finite nonnegative value is required.")
    return number


def _equal(left: float, right: float) -> bool:
    return math.isfinite(left) and math.isfinite(right) and math.isclose(left, right, rel_tol=1e-12, abs_tol=0.)


def _sum_finite(values, code: str) -> float:
    try:
        total = math.fsum(values)
    except OverflowError:
        _require(False, code, "Summed quantities or times exceed the finite supported range.")
    _require(math.isfinite(total), code, "Summed quantities or times must remain finite.")
    return total



def _checked_balance_change(before: float, change: float) -> float:
    """Preserve a represented positive movement or block unrepresentable stock.

    No absolute dust allowance, negative balance forgiveness, or unit rescaling.
    This helper belongs only to the inactive supplier component.
    """
    after = _sum_finite([before, change], "BALANCE_OVERFLOW")
    _require(after >= 0, "NEGATIVE_PHYSICAL_BALANCE", "A physical balance cannot become negative.")
    # The difference of two nearby large floats may not reproduce a small
    # represented movement to 1e-12 relative accuracy (cancellation). Bound
    # representation error in ULPs of the stored balance, not in physical units.
    # A movement that vanishes entirely is still prohibited, however small.
    actual_change = after - before
    rounding_budget = 2 * max(math.ulp(before), math.ulp(after))
    _require(after != before and abs(actual_change - change) <= rounding_budget,
             "QUANTITY_CHANGE_UNREPRESENTABLE",
             "The balance magnitude cannot represent this movement accurately; do not silently lose quantity.")
    return after


def build_direct_hub_requirements(demand: pd.DataFrame, hub_region_map: pd.DataFrame) -> pd.DataFrame:
    """Expand the existing approved allocation shares without changing inputs.

    No new geography, demand filtering, shipment rounding or Manila fallback is
    inferred. Missing direct eligibility is blocked later, never reallocated.
    """
    _schema(demand, DEMAND_COLUMNS, "DEMAND")
    _schema(hub_region_map, MAPPING_COLUMNS, "MAPPING")
    _require(not demand.empty, "DEMAND_REQUIRED", "Explicit weekly demand is required.")
    source = demand.copy(deep=True)
    for field in ("Product_ID", "Region"):
        source[field] = source[field].map(_text)
    dates = pd.to_datetime(source.Forecast_Week, errors="coerce", format="mixed")
    _require(dates.notna().all() and dates.eq(dates.dt.normalize()).all(),
             "DEMAND_DATES", "Forecast weeks require valid date-only timestamps.")
    source["Forecast_Week"] = dates.dt.strftime("%Y-%m-%d")
    _keys(source, ["Product_ID", "Region", "Forecast_Week"], "DEMAND")
    _require(source.Simulation_Eligible_Flag.map(lambda value: _text(value).upper() in TRUE).all(),
             "DEMAND_ELIGIBILITY", "Supply the existing eligible workload; this component does not filter demand.")
    _require(set(source.Region).issubset(APPROVED_REGIONS), "DEMAND_REGIONS", "Unsupported geographic demand region.")
    mapping = hub_region_map.copy(deep=True)
    for field in ("Scenario", "Region", "Primary_Hub", "Mapping_Status"):
        mapping[field] = mapping[field].map(_text)
    flags = mapping.Active_Flag.map(lambda value: _text(value).upper())
    _require(flags.isin(TRUE | FALSE).all(), "MAPPING_FLAGS", "Active_Flag must be an explicit boolean.")
    mapping = mapping[mapping.Scenario.eq("DECENTRALIZED") & flags.isin(TRUE)].copy()
    _require(not mapping.empty and mapping.Mapping_Status.eq("APPROVED").all(),
             "MAPPING_APPROVAL", "Existing decentralized customer-serving allocations must be explicitly approved.")
    _keys(mapping, ["Region", "Primary_Hub"], "MAPPING")
    mapping["Allocation_Share"] = mapping.Allocation_Share.map(
        lambda value: _quantity(value, "MAPPING_SHARE", positive=True))
    _require(mapping.Allocation_Share.le(1).all(), "MAPPING_SHARE", "Allocation share exceeds one.")
    for region, group in mapping.groupby("Region"):
        _require(_equal(math.fsum(group.Allocation_Share), 1), "MAPPING_CONSERVATION",
                 f"Existing allocation shares for {region} must sum to one.")
    allocations_by_region = {region: tuple(group.sort_values("Primary_Hub").itertuples())
                             for region, group in mapping.groupby("Region")}
    rows = []
    for record in source.sort_values(["Forecast_Week", "Product_ID", "Region"]).itertuples():
        quantity = _quantity(record.Regional_Forecast_Qty, "DEMAND_QUANTITY")
        allocations = allocations_by_region.get(record.Region, ())
        _require(bool(allocations), "MAPPING_MISSING_REGION", f"No approved allocation for {record.Region}.")
        allocated_quantities = []
        for allocation in allocations:
            if quantity == 0:
                continue
            # Full tuple encoding avoids row-number dependence and identifier collisions.
            identity = [record.Product_ID, record.Region, record.Forecast_Week, allocation.Primary_Hub]
            allocated = quantity * allocation.Allocation_Share
            _require(allocated > 0, "ALLOCATION_UNDERFLOW",
                     f"{identity}: positive demand/share multiplication underflowed; no quantity may be silently lost.")
            allocated_quantities.append(allocated)
            rows.append(dict(Requirement_ID=json.dumps(identity, separators=(",", ":")),
                Product_ID=record.Product_ID, Region=record.Region, Forecast_Week=record.Forecast_Week,
                Receiving_Hub=allocation.Primary_Hub, Required_Qty=allocated))
        _require(math.isclose(math.fsum(allocated_quantities), quantity, rel_tol=1e-12, abs_tol=0.),
                 "ALLOCATION_CONSERVATION", "Allocation must conserve each source quantity without absolute-tolerance erasure.")
    return pd.DataFrame(rows, columns=REQUIREMENT_COLUMNS)


@dataclass(frozen=True)
class DirectHubEvaluationResult:
    events: pd.DataFrame
    inventory: pd.DataFrame
    requirements: pd.DataFrame

    @property
    def readiness(self) -> dict[str, str]:
        return dict(Scenario_ID=SCENARIO_ID, Topology=TOPOLOGY, Topology_Status="INACTIVE",
                    Operational_Status="NOT_READY", TLC_Status="NOT_READY",
                    Resource_Utilization_Status="NOT_READY", Final_Recommendation_Status="NOT_READY")

    @property
    def cost_summary(self) -> pd.DataFrame:
        # No executable shipment-cost method is approved by the Phase 2A schema.
        return pd.DataFrame([dict(Scenario=SCENARIO_ID, Total_Logistics_Cost=float("nan"),
            Supplier_Inbound_Transportation_Cost=float("nan"), TLC_Status="NOT_READY",
            Supplier_Inbound_Status="NOT_READY_SUPPLIER_SHIPMENT_COSTING_REQUIRED",
            TLC_Blockers="Isolated supplier events only; shipment costing, customer delivery, holding, facility and resource evidence require separate validation.")])


class DirectSupplierHubReplenishment:
    """One-shot supplier-side SimPy evaluation with no production activation.

    Explicit orders plus explicitly assigned opening-stock coverage must exactly
    cover the original weekly demand at its existing allocated destinations.
    Customer demand consumption/delivery is intentionally not simulated here.
    """

    def __init__(self, *, config: pd.DataFrame, lanes: pd.DataFrame,
                 supplier_origins: pd.DataFrame, product_master: pd.DataFrame,
                 demand: pd.DataFrame, hub_region_map: pd.DataFrame,
                 supplier_orders: pd.DataFrame, opening_inventory: pd.DataFrame,
                 opening_coverage: pd.DataFrame, execution_evidence: pd.DataFrame,
                 product_groups: pd.DataFrame | None = None,
                 assumption_register: pd.DataFrame | None = None,
                 capstone_service: bool = False, serving_policy: pd.DataFrame | None = None):
        # Reject malformed duplicate schemas before invoking the unchanged 2A validator.
        for name, frame in (("CONFIG", config), ("LANES", lanes), ("SUPPLIER_ORIGINS", supplier_origins),
                            ("PRODUCT_MASTER", product_master), ("PRODUCT_GROUPS", product_groups),
                            ("ASSUMPTIONS", assumption_register)):
            if frame is not None:
                _require(frame.columns.is_unique, f"{name}_DUPLICATE_COLUMNS", "Column names must be unique.")
        self._capstone_service = capstone_service
        if capstone_service:
            from analytics.simulation.capstone_scenario import validate_service_lanes, build_served_requirements
            _require(isinstance(serving_policy, pd.DataFrame), "SERVING_POLICY_REQUIRED", "Supply documented client stocking/serving classifications.")
            contract = validate_service_lanes(config, lanes, supplier_origins=supplier_origins,
                product_master=product_master, product_groups=product_groups)
        else:
            _require(serving_policy is None, "CAPSTONE_SCOPE_REQUIRED", "Documented serving adaptation must use the explicit capstone service path.")
            contract = validate_direct_supplier_hub_contract(config, lanes, supplier_origins=supplier_origins,
                product_master=product_master, product_groups=product_groups, assumption_register=assumption_register)
        if contract.contract_status != "COMPLETE":
            raise DirectHubInputError(contract.report)
        self._contract_report = contract.report
        if capstone_service:
            requirements, self._serving_trace = build_served_requirements(demand, hub_region_map, serving_policy)
            # Missing costs remain blank, never zero; the strict cost validator
            # still receives/validates its own full evidence contract.
            lanes = lanes.reindex(columns=list(dict.fromkeys([*lanes.columns, *LANE_COLUMNS])))
        else:
            requirements = build_direct_hub_requirements(demand, hub_region_map)
            self._serving_trace = pd.DataFrame()
        evidence_columns = ("Plan_Evidence_Source", "Opening_Evidence_Source", "Coverage_Evidence_Source", "Approval_Scope_Reference") if capstone_service else EVIDENCE_COLUMNS
        _schema(execution_evidence, evidence_columns, "EXECUTION_EVIDENCE")
        if capstone_service:
            execution_evidence = execution_evidence.reindex(columns=list(dict.fromkeys([*execution_evidence.columns, *EVIDENCE_COLUMNS])))
        _require(len(execution_evidence) == 1, "EXECUTION_EVIDENCE_ROW", "One evidence/approval record must bind these execution inputs.")
        evidence = execution_evidence.iloc[0].map(_text)
        if capstone_service:
            _require(all(evidence[field] for field in ("Plan_Evidence_Source", "Opening_Evidence_Source", "Coverage_Evidence_Source", "Approval_Scope_Reference")),
                     "EXECUTION_INPUT_BASIS", "Orders, opening proxies and coverage need explicit documentary/scenario input references; no new signature is inferred.")
        else:
            _require(evidence.Approval_Status == "APPROVED" and all(evidence[field] for field in EVIDENCE_COLUMNS),
                     "EXECUTION_EVIDENCE_APPROVAL", "Orders, opening balances and coverage require evidence and approval scoped by both topology approvals.")
        _schema(supplier_orders, ORDER_COLUMNS, "ORDERS")
        _schema(opening_inventory, OPENING_COLUMNS, "OPENING")
        _schema(opening_coverage, COVERAGE_COLUMNS, "COVERAGE")
        _keys(supplier_orders, ["Supplier_Order_ID"], "ORDERS")
        _keys(opening_inventory, ["Product_ID", "Hub_ID"], "OPENING")
        _keys(opening_coverage, ["Requirement_ID"], "COVERAGE")
        self._requirements = requirements.copy(deep=True)
        required = {row.Requirement_ID: row for row in requirements.itertuples()}
        eligible_products = set(product_master.loc[product_master.Simulation_Use.eq("INCLUDE_PHYSICAL_SIM"), "Product_ID"].map(_text))
        lane_rows = {_text(row.Lane_ID): row.map(_text) for _, row in lanes.iterrows()}
        lane_products = {}
        for lane_id, lane in lane_rows.items():
            products = set(_ids(lane.Eligible_Product_IDs_JSON))
            for group in _ids(lane.Eligible_Product_Groups_JSON):
                members = product_groups[product_groups.Product_Group_ID.map(_text).eq(group)]
                products.update(members.Product_ID.map(_text))
            lane_products[lane_id] = products
        designated_hubs = set(_ids(config.iloc[0].Receiving_Hubs_JSON))
        self._inventory: dict[tuple[str, str], dict[str, float]] = {}
        for row in opening_inventory.itertuples():
            key = (_text(row.Product_ID), _text(row.Hub_ID))
            _require(key[0] in eligible_products and key[1] in designated_hubs, "OPENING_REFERENCE", "Opening inventory requires eligible products and designated hubs.")
            _require(any(lane.Receiving_Hub == key[1] and key[0] in lane_products[lane_id]
                         for lane_id, lane in lane_rows.items()), "OPENING_LANE_ELIGIBILITY", "No validated product/lane eligibility for this opening state.")
            initial = _quantity(row.Initial_Inventory, "OPENING_INVENTORY")
            on_order = _quantity(row.Initial_On_Order, "OPENING_ON_ORDER")
            backorder = _quantity(row.Initial_Backorder, "OPENING_BACKORDER")
            _require(on_order == 0 and backorder == 0, "OPENING_PIPELINE_UNSUPPORTED",
                     "Nonzero pre-horizon pipelines/backorders require explicit schedules; aggregate balances alone are not supported.")
            self._inventory[key] = dict(initial=initial, on_hand=initial, on_order=on_order, receipts=0.0)
        _require(all((row.Product_ID, row.Receiving_Hub) in self._inventory for row in required.values()),
                 "OPENING_STATES_REQUIRED", "Every allocated demand destination needs explicit opening inventory; no defaults.")
        coverage = {_text(row.Requirement_ID): _quantity(row.Opening_Coverage_Qty, "OPENING_COVERAGE_QUANTITY")
                    for row in opening_coverage.itertuples()}
        _require(set(coverage) == set(required), "COVERAGE_REQUIREMENTS", "Explicit opening coverage is required exactly once per requirement, including zero coverage.")
        coverage_by_state = {}
        for identifier, requirement in required.items():
            coverage_by_state.setdefault((requirement.Product_ID, requirement.Receiving_Hub), []).append(coverage[identifier])
        for key, state in self._inventory.items():
            used = _sum_finite(coverage_by_state.get(key, []), "OPENING_COVERAGE_OVERFLOW")
            _require(used <= state["initial"] or _equal(used, state["initial"]), "OPENING_COVERAGE_CONSERVATION",
                     "Opening stock cannot cover more demand than the explicitly supplied opening balance.")
        plan = []
        supplied_by_requirement, supplied_by_state = {}, {}
        for row in supplier_orders.itertuples():
            requirement_id, lane_id = _text(row.Requirement_ID), _text(row.Lane_ID)
            _require(requirement_id in required, "ORDER_REQUIREMENT", "Unknown demand requirement; no extra supplier workload allowed.")
            _require(lane_id in lane_rows, "ORDER_LANE", "Unknown supplier lane; no rate or route fallback.")
            requirement, lane = required[requirement_id], lane_rows[lane_id]
            _require(lane.Receiving_Hub == requirement.Receiving_Hub and requirement.Product_ID in lane_products[lane_id],
                     "ORDER_LANE_ELIGIBILITY", "Selected lane must replenish this requirement's exact receiving hub and eligible product.")
            quantity = _quantity(row.Quantity, "ORDER_QUANTITY", positive=True)
            order_day = _quantity(row.Order_Day, "ORDER_DAY")
            total_lead = _number(lane.get("Total_Inbound_Lead_Time_Days")) if capstone_service else None
            lead = total_lead if total_lead is not None else _sum_finite((float(lane[field]) for field in ("Supplier_Processing_Days", "Transport_Days", "Customs_Days")), "ORDER_TIME_OVERFLOW")
            _require(math.isfinite(lead) and math.isfinite(order_day + lead), "ORDER_TIME_OVERFLOW", "Order/receipt times must be finite.")
            plan.append(dict(order_id=_text(row.Supplier_Order_ID), requirement=requirement,
                             lane=lane.copy(), quantity=quantity, order_day=order_day, lead=lead))
            supplied_by_requirement.setdefault(requirement_id, []).append(quantity)
            supplied_by_state.setdefault((requirement.Product_ID, requirement.Receiving_Hub), []).append(quantity)
        for identifier, requirement in required.items():
            supplied = _sum_finite(supplied_by_requirement.get(identifier, []), "SUPPLY_OVERFLOW")
            supplied_coverage = supplied + coverage[identifier]
            conserved = (_equal(supplied_coverage, requirement.Required_Qty) or
                         (capstone_service and supplied_coverage < requirement.Required_Qty))
            _require(conserved, "REQUIREMENT_CONSERVATION",
                     f"{identifier}: supplier orders/opening coverage must not duplicate demand; strict legacy-direct fixtures additionally require complete planned coverage.")
        for key, state in self._inventory.items():
            _sum_finite([state["initial"], *supplied_by_state.get(key, [])],
                        "INVENTORY_OVERFLOW")
        self._plan = tuple(sorted(plan, key=lambda order: (order["order_day"], order["order_id"])))
        self._evidence = evidence.copy()
        self._env = simpy.Environment()
        self._logger = EventLogger(pd.to_datetime(demand.Forecast_Week, format="mixed").min())
        self._outstanding: dict[str, dict] = {}
        self._outstanding_by_state: dict[tuple, dict] = {}
        self._started = False

    def _log(self, event_type: str, order: dict, before: float) -> None:
        requirement, lane = order["requirement"], order["lane"]
        state = self._inventory[(requirement.Product_ID, requirement.Receiving_Hub)]
        self._logger.log(sim_day=self._env.now, Scenario=SCENARIO_ID, Topology=TOPOLOGY,
            Evaluation_Scope="ISOLATED_SUPPLIER_COMPONENT", Event_Type=event_type,
            Supplier_Order_ID=order["order_id"], Requirement_ID=requirement.Requirement_ID,
            Order_ID=None, Product_ID=requirement.Product_ID, Region=requirement.Region,
            Hub_ID=requirement.Receiving_Hub, Primary_Hub=requirement.Receiving_Hub,
            Quantity=order["quantity"], Inventory_Before=before, Inventory_After=state["on_hand"],
            On_Order=state["on_order"], Backorders=0.0, Source="SUPPLIER",
            Movement_Class="SUPPLIER_TO_MANILA" if requirement.Receiving_Hub == "MANILA" else "SUPPLIER_TO_SATELLITE",
            Transport_Mode=lane.Transport_Mode, Lead_Time_Days=order["lead"], Lane_ID=lane.Lane_ID,
            Lead_Time_Boundary=lane.get('Lead_Time_Boundary', 'EXPLICIT_PROCESSING_TRANSPORT_CUSTOMS_COMPONENTS'),
            Lead_Time_Source=lane.get('Lead_Time_Source', lane.Evidence_Source),
            Supplier_ID=lane.Supplier_ID, Supplier_Origin_ID=lane.Supplier_Origin_ID,
            Supplier_Processing_Days=_number(lane.Supplier_Processing_Days),
            Transport_Days=_number(lane.Transport_Days), Customs_Days=_number(lane.Customs_Days),
            Cost_Layer="SUPPLIER_INBOUND_TRANSPORT", Cost_Status="NOT_READY_SHIPMENT_COSTING_REQUIRED",
            Evidence_Source=lane.Evidence_Source, Approval_Reference=lane.Approval_Reference,
            Execution_Approval_Reference=self._evidence.Approval_Reference,
            Notes="Proposed inactive topology. Supplier-side evaluation only; no transfer, customer shipment or approved TLC is inferred.")

    def _supplier_order(self, order: dict):
        yield self._env.timeout(order["order_day"])
        requirement = order["requirement"]
        state = self._inventory[(requirement.Product_ID, requirement.Receiving_Hub)]
        _require(order["order_id"] not in self._outstanding, "DUPLICATE_SUPPLIER_ORDER", "Supplier order already outstanding.")
        state["on_order"] = _checked_balance_change(state["on_order"], order["quantity"])
        self._outstanding[order["order_id"]] = order
        state_orders = self._outstanding_by_state.setdefault((requirement.Product_ID, requirement.Receiving_Hub), {})
        state_orders[order["order_id"]] = order
        self._log("REPLENISHMENT_ORDER", order, state["on_hand"])
        yield self._env.timeout(order["lead"])
        before = state["on_hand"]
        _require(order["order_id"] in self._outstanding, "DUPLICATE_SUPPLIER_RECEIPT", "Receipt requires an outstanding order.")
        remaining = [item["quantity"] for identifier, item in state_orders.items() if identifier != order["order_id"]]
        # Recompute from identified open orders; subtraction/clamping must not
        # erase a second positive tiny order when the first receipt arrives.
        state["on_order"] = _sum_finite(remaining, "ON_ORDER_OVERFLOW")
        state["on_hand"] = _checked_balance_change(state["on_hand"], order["quantity"])
        state["receipts"] = _checked_balance_change(state["receipts"], order["quantity"])
        del self._outstanding[order["order_id"]]
        del state_orders[order["order_id"]]
        self._log("REPLENISHMENT_RECEIPT", order, before)

    def run_isolated(self, *, until_day: float | None = None) -> DirectHubEvaluationResult:
        """Run once, entirely in memory; an optional cutoff excludes that instant.

        Only explicit orders are scheduled. There is no monthly review, forecast
        importer, automatic reorder, customer consumption or transfer process.
        """
        _require(not self._started, "ALREADY_SCHEDULED", "An evaluation cannot schedule or run its supplier orders twice.")
        if until_day is not None:
            until_day = _quantity(until_day, "EVALUATION_CUTOFF", positive=True)
        self._started = True
        for order in self._plan:
            self._env.process(self._supplier_order(order))
        self._env.run(until=until_day)
        rows = []
        for (product, hub), state in sorted(self._inventory.items()):
            _require(_equal(state["on_hand"], state["initial"] + state["receipts"]),
                     "INVENTORY_CONSERVATION", "Supplier-side stock must equal explicit opening stock plus received quantity.")
            rows.append(dict(Scenario=SCENARIO_ID, Product_ID=product, Hub_ID=hub,
                Initial_Inventory=state["initial"], Final_On_Hand=state["on_hand"],
                Final_On_Order=state["on_order"], Final_Backorders=0.0, Supplier_Received_Qty=state["receipts"]))
        return DirectHubEvaluationResult(self._logger.to_frame(), pd.DataFrame(rows), self._requirements.copy(deep=True))
