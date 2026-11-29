"""Isolated Phase 2C integration; no production registration or file I/O.

Phase 2B owns validated supplier orders. The unchanged legacy customer routines
consume the *same* inventory states. All additional operating policies are
explicit approved inputs; no forecasting, route fallback or cost approval occurs.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math

import numpy as np
import pandas as pd
from simpy.events import Event

from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID, TOPOLOGY, _text
from analytics.simulation.direct_supplier_hub_engine import (
    DirectHubEvaluationResult, DirectSupplierHubReplenishment,
    FALSE, TRUE, _equal, _keys, _quantity, _require, _schema, _sum_finite,
)
from analytics.simulation.engine import EventLogger, InventoryState, MedTekSimulation, QTY_EPS
from analytics.simulation.kpi import build_kpi_summary
from analytics.simulation.direct_supplier_hub_methodology import (
    CLIENT_RANGES, FIXED_ROUTES, rules_fingerprint, validated_customer_rules, workload_fingerprint,
)


POLICY_COLUMNS = (
    "Allow_Partial_Fulfillment", "Backorder_Policy", "Inventory_Allocation_Policy",
    "Opening_Coverage_Policy", "Missing_Eligibility_Policy", "Emergency_Transfer_Policy",
    "Same_Day_Event_Priority", "Evidence_Source", "Approval_Status", "Approval_Reference", "Approved_By",
)
CUSTOMER_ROUTE_COLUMNS = (
    "Product_ID", "Region", "Hub_ID", "Transport_Mode", "Transit_Days",
    "On_Time_Threshold_Days", "Evidence_Source", "Approval_Status", "Approval_Reference", "Approved_By",
)
METHODOLOGY_NOTES = (
    "KPI formulas are unchanged. Customer transit and deadlines use explicit approved route inputs, "
    "not the legacy geography/mode proxy. Align these assumptions before comparing scenarios.",
    "The legacy partial-fulfillment flag governs immediate demand only; FIFO backorder recovery "
    "may release partial quantities. This existing behavior is retained.",
    "Opening coverage reconciles supply planning only; physical stock is shared by Product x Hub. "
    "Supplier orders are not stock reservations for particular customer orders.",
    "As in the legacy engine, events drain to completion beyond the last forecast week; availability "
    "and average inventory are capped at last forecast week plus seven days.",
)


def _validate_policies(policy: pd.DataFrame, routes: pd.DataFrame, requirements: pd.DataFrame, delivery_method=FIXED_ROUTES, capstone_service=False):
    _require(isinstance(policy, pd.DataFrame), "FULFILLMENT_POLICY_REQUIRED", "An explicit fulfillment-policy table is required.")
    _require(isinstance(routes, pd.DataFrame), "CUSTOMER_ROUTES_REQUIRED", "An explicit customer-route table is required.")
    _schema(policy, POLICY_COLUMNS, "FULFILLMENT_POLICY")
    _require(len(policy) == 1, "FULFILLMENT_POLICY_ROW", "Exactly one explicit fulfillment policy is required.")
    row = policy.iloc[0].map(_text)
    flag = row.Allow_Partial_Fulfillment.upper()
    _require(flag in TRUE | FALSE, "PARTIAL_FULFILLMENT_POLICY", "Provide an explicit boolean; no default is applied.")
    supported = dict(Backorder_Policy="FIFO", Inventory_Allocation_Policy="SHARED_PRODUCT_HUB_FIFO",
                     Opening_Coverage_Policy="PLANNING_ONLY", Missing_Eligibility_Policy="BLOCK",
                     Emergency_Transfer_Policy="DISABLED")
    for field, value in supported.items():
        _require(row[field] == value, f"POLICY:{field}", f"Only explicitly approved {value} is supported in this isolated workflow.")
    _require(row.Same_Day_Event_Priority in {"RECEIPTS_BEFORE_DEMAND", "DEMAND_BEFORE_RECEIPTS"},
             "SAME_DAY_EVENT_POLICY", "Choose explicit same-day receipt/demand priority; timestamps are never perturbed.")
    _require((capstone_service and row.Approval_Status in {"CLIENT_PROVIDED", "DOCUMENTED_POLICY_REUSE"}
              and bool(row.Evidence_Source) and bool(row.Approval_Reference)) or
             (row.Approval_Status == "APPROVED" and all(row[field] for field in
             ("Evidence_Source", "Approval_Reference", "Approved_By"))), "FULFILLMENT_POLICY_APPROVAL",
             "Fulfillment policies need evidence and explicit approval covered by the client/adviser topology approval scope.")
    route_columns = CUSTOMER_ROUTE_COLUMNS if delivery_method == FIXED_ROUTES else tuple(
        column for column in CUSTOMER_ROUTE_COLUMNS if column not in {"Transit_Days", "On_Time_Threshold_Days"})
    _schema(routes, route_columns, "CUSTOMER_ROUTES")
    if delivery_method == CLIENT_RANGES:
        _require(bool(_text(row.get("Customer_Mode_Proxy_Approval_Reference"))), "CUSTOMER_MODE_PROXY_APPROVAL",
                 "Explicit approval to use the established model-design geography proxy is required; it is not a client per-order mode rule.")
    _keys(routes, ["Product_ID", "Region", "Hub_ID"], "CUSTOMER_ROUTES")
    route_map = {}
    for _, route in routes.iterrows():
        route = route.map(_text)
        key = (route.Product_ID, route.Region, route.Hub_ID)
        _require(route.Transport_Mode in {"AIR", "SEA", "LAND"}, "CUSTOMER_ROUTE_MODE", "Explicit customer transport mode required.")
        if delivery_method == FIXED_ROUTES:
            transit = _quantity(route.Transit_Days, "CUSTOMER_TRANSIT", positive=True)
            deadline = _quantity(route.On_Time_Threshold_Days, "CUSTOMER_DEADLINE", positive=True)
        else:
            _require(not _text(route.get("Transit_Days")) and not _text(route.get("On_Time_Threshold_Days")),
                     "AMBIGUOUS_CUSTOMER_RULE", "Do not provide fixed transit/deadline overrides with the client-range methodology.")
            transit = deadline = None
        _require((capstone_service and route.Approval_Status in {"CLIENT_PROVIDED", "DOCUMENTED_POLICY_REUSE"}
                  and bool(route.Evidence_Source) and bool(route.Approval_Reference)) or
                 (route.Approval_Status == "APPROVED" and all(route[field] for field in
                 ("Evidence_Source", "Approval_Reference", "Approved_By"))), "CUSTOMER_ROUTE_APPROVAL",
                 "Every customer route needs evidence, approval reference and approver; provided or proposed is insufficient.")
        route_map[key] = dict(mode=route.Transport_Mode, transit=transit, deadline=deadline,
                              evidence=route.Evidence_Source, approval=route.Approval_Reference)
    needed = {(item.Product_ID, item.Region, item.Receiving_Hub) for item in requirements.itertuples()}
    _require(set(route_map) == needed, "CUSTOMER_ROUTE_COVERAGE",
             "Supply exactly one approved route per demanded Product/Region/Hub; no implicit mode or deadline fallback.")
    return row, flag in TRUE, route_map


class _FulfillmentLogger(EventLogger):
    """Add direct-topology provenance without altering inherited KPI event fields."""

    def __init__(self, kernel):
        super().__init__(kernel.start_date)
        self._kernel = kernel

    def log(self, **kwargs):
        if self._kernel.quantity_epsilon == 0:
            kwargs["Quantity_Accounting"] = "ALL_POSITIVE_V1"
        kwargs["Topology"] = TOPOLOGY
        kwargs["Evaluation_Scope"] = "ISOLATED_DIRECT_HUB_FULFILLMENT"
        kwargs["Fulfillment_Policy_Approval_Reference"] = self._kernel.policy.Approval_Reference
        key = (kwargs.get("Product_ID"), kwargs.get("Hub_ID"))
        state = self._kernel.inventory.get(key)
        if kwargs.get("Source") == "SUPPLIER" and state is not None:
            kwargs["Backorders"] = state.backorders
            kwargs["Notes"] = "Validated direct supplier event; destination stock is shared with the isolated customer workflow. Inbound costs remain NOT_READY."
        route_key = (kwargs.get("Product_ID"), kwargs.get("Region"), kwargs.get("Hub_ID"))
        route = self._kernel.routes.get(route_key)
        if route is not None:
            kwargs["Customer_Route_Evidence_Source"] = route["evidence"]
            kwargs["Customer_Route_Approval_Reference"] = route["approval"]
            if kwargs.get("Event_Type") in {"DEMAND_ARRIVAL", "FULFILLMENT", "STOCKOUT", "DELIVERY_COMPLETED"}:
                day = kwargs.get("Demand_Day", kwargs["sim_day"])
                week = (self.start_date + pd.Timedelta(days=day)).strftime("%Y-%m-%d")
                kwargs["Requirement_ID"] = json.dumps([route_key[0], route_key[1], week, route_key[2]], separators=(",", ":"))
        serving = getattr(self._kernel, "serving_evidence", {}).get(kwargs.get("Requirement_ID"))
        if serving is not None and hasattr(serving, "Serving_Assumption_ID"):
            kwargs["Serving_Assumption_ID"] = serving.Serving_Assumption_ID
            kwargs["Original_Allocations_JSON"] = serving.Original_Allocations_JSON
        if kwargs.get("Event_Type") == "DELIVERY_COMPLETED":
            kwargs["Notes"] = ("Demand-to-completion includes waiting. Transit samples the explicitly supplied client range; OTIF uses its upper bound. Mode is the approved model-design geography proxy."
                               if self._kernel.delivery_method == CLIENT_RANGES else
                               "Demand-to-completion lead time includes backorder waiting. Transit and on-time threshold come from the explicit approved customer route, not the legacy mode proxy.")
            kwargs["Delivery_Fragment_ID"] = f"DIRECT-DLV-{self._kernel.delivery_fragments:08d}"
            self._kernel.delivery_fragments += 1
        elif kwargs.get("Event_Type") == "FULFILLMENT":
            kwargs["Notes"] = "Immediate inventory fulfillment; customer delivery uses the explicit approved route policy. Later recovery does not erase original shortages."
        super().log(**kwargs)


class _CustomerKernel(MedTekSimulation):
    """Reuse legacy customer and availability routines, without legacy initialization.

    Calling the legacy constructor would build a Manila upstream buffer and
    import policy. Instead every state comes from Phase 2B's validated opening
    balances. Only customer routines and inventory clocks are used here.
    """

    def __init__(self, supplier, policy, allow_partial, routes, start_date, horizon,
                 delivery_method=FIXED_ROUTES, prepared_rules=None, random_seed=None):
        self.quantity_epsilon = 0.0 if supplier._capstone_service else QTY_EPS
        self.scenario = SCENARIO_ID
        self.env = supplier._env
        self.start_date = start_date
        self.simulation_horizon_days = horizon
        self.policy = policy
        self.routes = routes
        self.delivery_method = delivery_method
        self._lead_time_rules = prepared_rules or {}
        self.rng = np.random.default_rng(random_seed) if delivery_method == CLIENT_RANGES else None
        self.allow_partial_fulfillment = allow_partial
        self.backorder_allowed = True  # validated explicit FIFO policy
        self.customer_backorder_queue = {}
        self.inventory = {}
        self.delivery_fragments = 0
        self.logger = _FulfillmentLogger(self)
        for (product, hub), opening in supplier._inventory.items():
            self.inventory[(product, hub)] = InventoryState(
                scenario=SCENARIO_ID, product_id=product, hub_id=hub,
                on_hand=opening["initial"], on_order=0., backorders=0.,
                policy_type="EXPLICIT_DIRECT_SUPPLIER_PLAN", policy_notation="EXPLICIT_PLAN",
                policy_source=supplier._evidence.Approval_Reference or supplier._evidence.Opening_Evidence_Source, replenishment_source="SUPPLIER",
                replenishment_trigger="EXPLICIT_VALIDATED_ORDERS", replenishment_order_logic="EXPLICIT_VALIDATED_ORDERS",
                replenishment_lead_time_days=float("nan"), lead_time_source="VALIDATED_PER_ORDER_LANE",
                transport_mode_basis="VALIDATED_PER_ORDER_LANE", review_cycle_days=float("nan"),
                target_coverage_days=float("nan"), reorder_point_s=float("nan"), order_up_to_s=float("nan"),
                satellite_eligible_flag=hub != "MANILA", required_policy_flag=True, policy_status="ISOLATED_VALIDATED_INPUTS",
            )

        self._anonymous_backorders = {key: state.backorders for key, state in self.inventory.items()}

    def run(self):
        _require(False, "LEGACY_RUN_FORBIDDEN", "Use the isolated fulfillment workflow; no legacy scheduling is allowed.")

    def _process_customer_demand(self, **kwargs):
        state = self.inventory[(kwargs["product_id"], kwargs["fulfillment_hub"])]
        if self.quantity_epsilon:
            self._guard_customer_precision(state.on_hand, kwargs["quantity"])
        return super()._process_customer_demand(**kwargs)

    @staticmethod
    def _guard_customer_precision(stock, requested):
        gap = abs(stock - requested)
        _require(not (0 < stock <= QTY_EPS or 0 < requested <= QTY_EPS or 0 < gap <= QTY_EPS),
                 "CUSTOMER_PRECISION_COORDINATION_REQUIRED",
                 "Shared customer routines clamp/suppress this positive stock, shortage or remainder; coordinated customer and KPI methodology validation is required.")

    def _fulfill_inventory_backorders(self, *, state, source):
        if self.quantity_epsilon and state.backorders > 0:
            self._guard_customer_precision(state.on_hand, state.backorders)
            available = min(state.on_hand, state.backorders)
            for record in self.customer_backorder_queue.get((state.product_id, state.hub_id), []):
                pending = record["Remaining_Qty"]
                _require(not 0 < pending <= QTY_EPS, "CUSTOMER_PRECISION_COORDINATION_REQUIRED",
                         "A tiny FIFO fragment cannot be silently removed from recovery.")
                if available > 0 and pending > 0:
                    released = min(available, pending)
                    self._guard_customer_precision(available, pending)
                    available -= released
        return super()._fulfill_inventory_backorders(state=state, source=source)

    def _schedule_customer_delivery(self, *, state, order_id, region, quantity, demand_day,
                                    primary_hub, allocation_share, fallback_flag, source):
        _require(quantity > self.quantity_epsilon, "CUSTOMER_PRECISION_COORDINATION_REQUIRED",
                 "Tiny delivery fragments require coordinated customer/KPI validation; no route-method bypass.")
        if self.delivery_method == CLIENT_RANGES:
            return MedTekSimulation._schedule_customer_delivery(
                self, state=state, order_id=order_id, region=region, quantity=quantity, demand_day=demand_day,
                primary_hub=primary_hub, allocation_share=allocation_share, fallback_flag=fallback_flag, source=source)
        route = self.routes[(state.product_id, region, state.hub_id)]
        _require(math.isfinite(float(self.env.now) + route["transit"]), "DELIVERY_TIME_OVERFLOW", "Completion time must remain finite.")
        # Existing completion formula, waiting-time accounting and logical-order
        # identity are preserved. No mode/lead-time rule fallback is invoked.
        self.env.process(self._complete_customer_delivery(
            state=state, order_id=order_id, region=region, quantity=quantity,
            demand_day=demand_day, release_day=float(self.env.now), transit_days=route["transit"],
            on_time_threshold_days=route["deadline"], primary_hub=primary_hub,
            allocation_share=allocation_share, fallback_flag=fallback_flag,
            movement_class="MANILA_TO_CUSTOMER" if state.hub_id == "MANILA" else "SATELLITE_TO_CUSTOMER",
            transport_mode=route["mode"], mode_selection_basis="EXPLICIT_APPROVED_CUSTOMER_ROUTE", source=source,
        ))


class _SharedSupplierBalance:
    """Mapping view: supplier and customer code own one physical stock balance."""

    def __init__(self, state, kernel, opening):
        self.state, self.kernel = state, kernel
        self.metrics = dict(initial=opening["initial"], receipts=0.)

    def __getitem__(self, key):
        return getattr(self.state, key) if key in {"on_hand", "on_order"} else self.metrics[key]

    def __setitem__(self, key, value):
        if key == "on_hand":
            self.kernel._advance_availability_clock(self.state)
            self.state.on_hand = value
        elif key == "on_order":
            self.state.on_order = value
        else:
            self.metrics[key] = value


class _IntegratedSupplier(DirectSupplierHubReplenishment):
    def _supplier_order(self, order):
        # Execute the unchanged Phase 2B order/receipt process exactly once.
        yield from super()._supplier_order(order)
        requirement = order["requirement"]
        state = self.kernel.inventory[(requirement.Product_ID, requirement.Receiving_Hub)]
        self.kernel._fulfill_inventory_backorders(state=state, source="DIRECT_SUPPLIER_RECEIPT")

    def run_isolated(self, **kwargs):
        _require(False, "SUPPLIER_ONLY_RUN_FORBIDDEN", "Use the combined workflow so demand is scheduled once and stocks reconcile after consumption.")


@dataclass(frozen=True)
class DirectHubFulfillmentResult(DirectHubEvaluationResult):
    methodology: tuple = ()
    integrated_costs: pd.DataFrame | None = None
    integrated_resources: pd.DataFrame | None = None

    @property
    def readiness(self):
        from analytics.simulation.kpi import calculate_resource_utilization
        return super().readiness | {'Resource_Utilization_Status':
            calculate_resource_utilization(self.integrated_resources).status}

    @property
    def methodology_evidence(self):
        return dict(self.methodology)

    @property
    def methodology_notes(self):
        if self.methodology_evidence.get("Delivery_Method") == CLIENT_RANGES:
            return ("KPI formulas, client-range customer transit sampling and upper-bound OTIF deadlines match the established methodology. "
                    "The geography mode proxy is explicitly approved MODEL_DESIGN, not a client-provided per-order rule. "
                    "Release sequences differ across networks; equal seeds do not imply paired identical random draws.", *METHODOLOGY_NOTES[1:])
        return METHODOLOGY_NOTES

    @property
    def cost_summary(self):
        if self.integrated_costs is not None:
            return self.integrated_costs.copy(deep=True)
        summary = super().cost_summary
        summary["Customer_Delivery_Transportation_Cost"] = float("nan")
        summary["Customer_Delivery_Transport_Status"] = "NOT_READY_NOT_COSTED"
        summary["TLC_Blockers"] = "Isolated fulfillment only: supplier and customer shipment costing, holding/facility inputs and resource capacity require separate validation."
        return summary

    @property
    def kpi_summary(self):
        result = build_kpi_summary(self.events, scenario=SCENARIO_ID, inventory_snapshot=self.inventory,
                                   cost_summary=self.cost_summary, resource_summary=self.integrated_resources)
        # The unchanged legacy OTIF helper's explanatory note assumes geography
        # proxy v1. Correct the evidence description, never its numeric formula.
        result.loc[result.KPI.eq("Delivery Service Level / OTIF"), "Notes"] = self.methodology_notes[0]
        return result


class DirectSupplierHubFulfillment:
    """One-shot, in-memory demand/fulfillment integration for approved fixtures.

    All Phase 2B input arguments are required unchanged via supplier_inputs.
    No input reader, production runner or automated policy is introduced.
    """

    def __init__(self, *, fulfillment_policy: pd.DataFrame, customer_routes: pd.DataFrame,
                 delivery_method=FIXED_ROUTES, client_lead_time_rules=None, random_seed=None, **supplier_inputs):
        supplier = _IntegratedSupplier(**supplier_inputs)  # includes Phase 2A validation
        requirements = supplier._requirements
        _require(not requirements.empty, "POSITIVE_DEMAND_REQUIRED", "At least one positive allocated demand is required for fulfillment evaluation.")
        _require(requirements.Required_Qty.gt(0 if supplier._capstone_service else QTY_EPS).all(), "DEMAND_PRECISION_UNSUPPORTED",
                 "Allocated demand must exceed the existing customer engine quantity tolerance; do not silently discard sub-tolerance quantities.")
        _require(delivery_method in {FIXED_ROUTES, CLIENT_RANGES}, "CUSTOMER_DELIVERY_METHOD", "Unsupported isolated delivery methodology.")
        prepared_rules = None
        if delivery_method == CLIENT_RANGES:
            prepared_rules = validated_customer_rules(client_lead_time_rules)
            seed = _quantity(random_seed, "RANDOM_SEED_REQUIRED")
            _require(seed.is_integer(), "RANDOM_SEED_REQUIRED", "Provide an explicit nonnegative integer seed for reproducibility.")
            random_seed = int(seed)
        else:
            _require(client_lead_time_rules is None and random_seed is None, "UNUSED_CUSTOMER_RULES",
                     "Fixed-route evaluation must not silently ignore client rules or a random seed.")
        policy, allow_partial, routes = _validate_policies(fulfillment_policy, customer_routes, requirements, delivery_method, supplier._capstone_service)
        dates = pd.to_datetime(supplier_inputs["demand"].Forecast_Week, format="mixed")
        material_dates = pd.to_datetime(requirements.Forecast_Week)
        _require(dates.min() == material_dates.min() and dates.max() == material_dates.max(),
                 "DEMAND_WINDOW_ALIGNMENT", "Zero-demand endpoints would change the legacy material-demand horizon or the Phase 2B order-day origin. Supply aligned workloads; this workflow will not silently filter or shift dates.")
        start_date = dates.min()
        horizon = float((dates.max() - start_date).days) + 7.
        for order in supplier._plan:
            deadline = order["order_day"] + order["lead"]
            max_transit = max(rule["max"] for rule in prepared_rules.values()) if prepared_rules else max(route["transit"] for route in routes.values())
            _require(math.isfinite(deadline + max_transit),
                     "DELIVERY_TIME_OVERFLOW", "Receipt and subsequent delivery times must remain finite.")
        kernel = _CustomerKernel(supplier, policy, allow_partial, routes, start_date, horizon,
                                 delivery_method, prepared_rules, random_seed)
        if delivery_method == CLIENT_RANGES:
            for (product, region, hub), route in routes.items():
                expected_mode, _ = kernel._customer_delivery_mode(fulfillment_hub=hub, region=region)
                _require(route["mode"] == expected_mode, "CUSTOMER_MODE_ALIGNMENT", "Approved route modes must match the established geography proxy in client-range mode.")
        supplier.kernel = kernel
        supplier._logger = kernel.logger
        supplier._inventory = {key: _SharedSupplierBalance(kernel.inventory[key], kernel, opening)
                               for key, opening in supplier._inventory.items()}
        self._supplier, self._kernel = supplier, kernel
        self._requirements = requirements.copy(deep=True)
        self._methodology = tuple(dict(Delivery_Method=delivery_method, Random_Seed=random_seed,
            Customer_Rules_SHA256=rules_fingerprint(prepared_rules) if prepared_rules else None,
            Demand_Workload_SHA256=workload_fingerprint(supplier_inputs["demand"], quantity_epsilon=kernel.quantity_epsilon),
            Quantity_Epsilon=kernel.quantity_epsilon,
            Start_Date=start_date.isoformat(), Simulation_Horizon_Days=horizon,
            Allow_Partial_Fulfillment=allow_partial, Backorder_Policy=policy.Backorder_Policy,
            Same_Day_Event_Priority=policy.Same_Day_Event_Priority).items())
        mapping = supplier_inputs["hub_region_map"]
        self._shares = {(_text(item.Region), _text(item.Primary_Hub)): float(item.Allocation_Share)
                        for item in mapping.itertuples() if _text(item.Scenario) == "DECENTRALIZED"
                        and _text(item.Active_Flag).upper() in TRUE}
        kernel.serving_evidence = {row.Requirement_ID: row for row in requirements.itertuples()}
        self._started = False

    def _demand_event(self, requirement):
        kernel = self._kernel
        day = float((pd.Timestamp(requirement.Forecast_Week) - kernel.start_date).days)
        # SimPy normally uses priority 1 for timeouts. Explicit priority controls
        # same-time arrivals without adding tiny delays or changing timestamps.
        event = Event(kernel.env)
        event._ok, event._value = True, None
        priority = 2 if kernel.policy.Same_Day_Event_Priority == "RECEIPTS_BEFORE_DEMAND" else 0
        kernel.env.schedule(event, priority=priority, delay=day)
        yield event
        identity = [requirement.Product_ID, requirement.Region, requirement.Forecast_Week]
        kernel._process_customer_demand(
            product_id=requirement.Product_ID, region=requirement.Region, quantity=requirement.Required_Qty,
            primary_hub=requirement.Receiving_Hub, fulfillment_hub=requirement.Receiving_Hub,
            allocation_share=getattr(requirement, "Allocation_Share", self._shares.get((requirement.Region, requirement.Receiving_Hub))), fallback_flag=False,
            order_id="DIRECT-ORD:" + json.dumps(identity, separators=(",", ":")),
        )

    def run_isolated(self) -> DirectHubFulfillmentResult:
        _require(not self._started, "ALREADY_SCHEDULED", "Demand, supplier orders and receipts cannot be scheduled twice.")
        self._started = True
        supplier, kernel = self._supplier, self._kernel
        for order in supplier._plan:
            kernel.env.process(supplier._supplier_order(order))
        for requirement in self._requirements.itertuples():
            kernel.env.process(self._demand_event(requirement))
        kernel.env.run()
        kernel._finalize_availability_tracking()
        events = kernel.logger.to_frame()
        local_events = dict(tuple(events.groupby(["Product_ID", "Hub_ID"], sort=False)))
        rows = []
        for key, state in sorted(kernel.inventory.items()):
            balance = supplier._inventory[key]
            local = local_events.get(key, events.iloc[:0])
            immediate = _sum_finite(local.loc[local.Event_Type.eq("FULFILLMENT"), "Fulfilled_Qty"], "CONSUMPTION_OVERFLOW")
            recovered = _sum_finite(local.loc[local.Event_Type.eq("BACKORDER_FULFILLMENT"), "Quantity"], "CONSUMPTION_OVERFLOW")
            requested = _sum_finite(local.loc[local.Event_Type.eq("DEMAND_ARRIVAL"), "Quantity"], "DEMAND_OVERFLOW")
            delivered = _sum_finite(local.loc[local.Event_Type.eq("DELIVERY_COMPLETED"), "Quantity"], "DELIVERY_OVERFLOW")
            _require(_equal(state.on_hand + immediate + recovered, balance["initial"] + balance["receipts"]),
                     "INVENTORY_CONSERVATION", "Opening stock plus supplier receipts must equal remaining stock plus all customer releases.")
            _require(_equal(requested, immediate + recovered + state.backorders) and _equal(delivered, immediate + recovered),
                     "CUSTOMER_CONSERVATION", "Demand must equal releases plus pending backorders; completed deliveries must equal releases.")
            _require(state.on_hand >= 0 and _equal(state.on_order, 0) and
                     (supplier._capstone_service or _equal(state.backorders, 0)),
                     "FINAL_BALANCES", "Complete explicit supply must clear on-order and customer backorders without negative stock.")
            rows.append(dict(Scenario=SCENARIO_ID, Product_ID=key[0], Hub_ID=key[1],
                Initial_Inventory=balance["initial"], Final_On_Hand=state.on_hand,
                Final_On_Order=state.on_order, Final_Backorders=state.backorders,
                Supplier_Received_Qty=balance["receipts"], Customer_Released_Qty=immediate + recovered,
                Available_Duration_Days=state.available_duration_days, Availability_Tracked_Days=state.availability_tracked_days,
                Inventory_Quantity_Day_Area=state.inventory_quantity_day_area,
                Average_On_Hand=state.inventory_quantity_day_area / state.availability_tracked_days))
        supply_events = events[events.Event_Type.isin(["REPLENISHMENT_ORDER", "REPLENISHMENT_RECEIPT"])]
        supply_by_id = dict(tuple(supply_events.groupby("Supplier_Order_ID", sort=False))) if not supply_events.empty else {}
        _require(set(supply_by_id) == {order["order_id"] for order in supplier._plan},
                 "SUPPLIER_EVENT_IDENTITIES", "Supplier events must reference exactly the validated supplier order IDs.")
        for order in supplier._plan:
            linked = supply_by_id[order["order_id"]]
            _require(len(linked) == 2 and set(linked.Event_Type) == {"REPLENISHMENT_ORDER", "REPLENISHMENT_RECEIPT"}
                     and all(_equal(qty, order["quantity"]) for qty in linked.Quantity),
                     "SUPPLIER_EVENT_CONSERVATION", "Each validated supplier order must have exactly one order event and one matching receipt.")
        arrivals = events[events.Event_Type.eq("DEMAND_ARRIVAL")]
        _require(len(arrivals) == len(self._requirements)
                 and _equal(float(arrivals.Quantity.sum()), float(self._requirements.Required_Qty.sum())),
                 "DEMAND_EVENT_CONSERVATION", "Original allocated demand must arrive exactly once.")
        deliveries = events[events.Event_Type.eq("DELIVERY_COMPLETED")]
        _require(deliveries.empty or deliveries.Delivery_Fragment_ID.is_unique, "DUPLICATE_CUSTOMER_DELIVERY", "Every delivery fragment must complete exactly once.")
        expected_ids = set(self._requirements.Requirement_ID)
        _require(arrivals.Requirement_ID.is_unique and set(arrivals.Requirement_ID) == expected_ids
                 and (set(deliveries.Requirement_ID).issubset(expected_ids) if supplier._capstone_service else
                      set(deliveries.Requirement_ID) == expected_ids), "CUSTOMER_EVENT_IDENTITIES",
                 "Arrivals and deliveries must reference precisely the original allocated requirements.")
        arrival_quantities = arrivals.set_index("Requirement_ID").Quantity.to_dict()
        delivered_quantities = deliveries.groupby("Requirement_ID", sort=False).Quantity.sum().to_dict() if not deliveries.empty else {}
        for requirement in self._requirements.itertuples():
            _require(_equal(arrival_quantities[requirement.Requirement_ID], requirement.Required_Qty)
                     and ((_equal(delivered_quantities.get(requirement.Requirement_ID, 0.), requirement.Required_Qty) or
                           (supplier._capstone_service and delivered_quantities.get(requirement.Requirement_ID, 0.) < requirement.Required_Qty))), "LOGICAL_DEMAND_CONSERVATION",
                     "Each original allocated requirement must arrive once and be delivered in full without duplication.")
        return DirectHubFulfillmentResult(events, pd.DataFrame(rows), self._requirements.copy(deep=True), self._methodology)
