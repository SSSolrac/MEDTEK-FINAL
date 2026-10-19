# Phase 2B: inactive supplier-to-hub event component

## Implemented scope

`analytics.simulation.direct_supplier_hub_engine.DirectSupplierHubReplenishment`
implements supplier ordering, destination-specific in-transit balances and direct
inventory receipts in an isolated in-memory SimPy evaluation. It uses the exact
Phase 2A scenario ID `PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB` and topology
`SUPPLIER_DIRECT_TO_HUB`. These are proposed alternatives, not approved descriptions
of current MedTek operations. Both client and adviser approval remain mandatory.

No existing engine, production validator, input builder, runner, forecast,
allocation, customer-delivery costing, KPI, recommendation, import or frontend code
is changed. No scenario is registered with production runners. `Active_Flag` must
remain false. The original engine still rejects the new scenario ID. Nothing in
this component reads/writes files or loads production defaults.

The Phase 2A validator is invoked on every construction, with failures exposed as
`DirectHubInputError.report` using the existing blocker schema. Its `COMPLETE`
status is necessary, but never sufficient for production activation. The Phase 2A
contract and its always-inactive readiness properties remain unchanged.

## Why this is a separate supplier component

Phase 2A does not establish approved supplier selection/allocation, replenishment
review policy, reorder timing, opening stock or pre-horizon pipeline schedules.
It also documents freight formulas as evidence text rather than executable rules.
Inferring these would invent consequential simulation assumptions.

This phase therefore implements independently testable supplier events and
requires explicit orders and opening-stock coverage. It does not implement a
new automatic monthly/forecast order policy, consume customer demand, schedule
customer delivery, calculate the seven comparative KPIs or connect to the existing
customer engine. This prevents an incomplete proposal from producing misleading
end-to-end results. Requirements below are supply-planning obligations, not
physical customer shipment or delivery events.

## Required inputs

All inputs are supplied DataFrames; synthetic values exist only in unit tests.
See `DIRECT_SUPPLIER_HUB_CONTRACT.md` for mandatory Phase 2A inputs: config, lanes,
supplier origins, product master, optional product groups and referenced proposal
assumptions. Complete approval must apply to the actual supplied versions.

Additional tables:

| Table | Columns / meaning |
|---|---|
| `demand` | Existing `Product_ID`, `Region`, `Forecast_Week`, `Regional_Forecast_Qty`, `Simulation_Eligible_Flag`. Must already be the eligible weekly workload; no filtering or forecast regeneration is done. Duplicate Product/Region/Week rows are blocked. |
| `hub_region_map` | Existing `Scenario`, `Region`, `Primary_Hub`, `Allocation_Share`, `Active_Flag`, `Mapping_Status`. Existing DECENTRALIZED active rows must be approved, unique by Region/Hub and sum to one per region. No alternative shares or automatic Manila fallback are invented. |
| `supplier_orders` | `Supplier_Order_ID`, `Requirement_ID`, `Lane_ID`, `Quantity`, `Order_Day`. Unique order IDs, positive finite quantities and nonnegative finite days relative to the first forecast week. Each order explicitly selects its supplier lane. |
| `opening_inventory` | `Product_ID`, `Hub_ID`, `Initial_Inventory`, `Initial_On_Order`, `Initial_Backorder`. Unique eligible Product/Hub states with explicit finite nonnegative values. No opening stock defaults. Every allocated destination needs a state and validated product/lane eligibility. |
| `opening_coverage` | `Requirement_ID`, `Opening_Coverage_Qty`. Exactly one row per requirement, including explicit zero. Assigns the part of forecast demand to be met by opening stock rather than new supplier orders. |
| `execution_evidence` | Exactly one row with `Plan_Evidence_Source`, `Opening_Evidence_Source`, `Coverage_Evidence_Source`, `Approval_Status`, `Approval_Reference`, `Approved_By`, `Approval_Scope_Reference`. Status must be APPROVED; all fields required. Its evidence must bind actual orders, opening balances and coverage to both topology approvals. |

`build_direct_hub_requirements(demand, hub_region_map)` deterministically derives
`Requirement_ID`, `Product_ID`, `Region`, `Forecast_Week`, `Receiving_Hub`,
`Required_Qty`. IDs encode Product/Region/Week/Hub tuples. Quantities use the
original demand times the existing hub shares, without rounding. They do not
alter stored demand or forecast allocation. Zero-demand rows produce no supply
obligation. Reordering inputs does not change requirement identities.

For each requirement:

```
sum(explicit supplier order quantities) + Opening_Coverage_Qty = Required_Qty
```

For each Product/Hub, summed opening coverage cannot exceed explicit opening stock.
Coverage is a planning reservation only; this supplier component does not consume
that stock. Missing orders cannot be silently replaced by opening stock, and
opening stock cannot be counted as coverage more than once.

Nonzero opening on-order or backorder balances currently block execution. Their
associated pre-horizon orders/receipt dates or original customer obligations are
not available from aggregate balances alone. Negative order days are also blocked:
future work must represent approved pre-horizon pipelines explicitly.

## Event flow and safeguards

1. Validate Phase 2A evidence/approvals and all execution inputs before scheduling.
2. Resolve each explicit order to its requirement, exact receiving hub, supplier
   lane and eligible product/group membership. Other destinations/products block.
3. At `Order_Day`, increase only the receiving Product/Hub's on-order balance.
   Log one `REPLENISHMENT_ORDER` with `Supplier_Order_ID`, `Requirement_ID`,
   `Lane_ID`, supplier origin and evidence references.
4. Wait the selected lane's `Supplier_Processing_Days + Transport_Days +
   Customs_Days`. No 60-day Manila import or domestic transfer-time fallback.
   These are deterministic supplied durations, not an invented distribution.
5. At receipt, reduce that destination's on-order balance and increase its on-hand
   stock. Log one `REPLENISHMENT_RECEIPT`. A Cebu/CDO/Davao receipt never reads or
   deducts Manila on-hand and never creates a stock-transfer event.
6. Verify supplier-side stock equals opening stock plus receipts. A one-shot guard
   rejects repeat scheduling/runs. Split orders are allowed only if their quantities
   reconcile to the original requirement; new IDs cannot legitimize excess supply.

`run_isolated()` runs these explicitly supplied orders once and returns in-memory
events, supplier inventory and original derived requirements. An optional
`until_day` cutoff excludes events exactly at the cutoff, following SimPy's
numeric-until semantics. Pending quantities remain on-order. This is a new
evaluation API, not a production activation API.

## Costs and readiness

All supplier events carry `Cost_Layer=SUPPLIER_INBOUND_TRANSPORT` and
`Cost_Status=NOT_READY_SHIPMENT_COSTING_REQUIRED`. Event movement classes are
SUPPLIER_TO_MANILA or SUPPLIER_TO_SATELLITE as applicable; transport mode and lane
identity remain explicit. No transfer rate is used and no freight formula is
executed. A validated numeric quote does not establish consolidation, billable
shipment count, taxes, receiving costs or landed-cost overlap arithmetic.

Results always expose `Topology_Status=INACTIVE`, `Operational_Status=NOT_READY`,
`TLC_Status=NOT_READY`, `Resource_Utilization_Status=NOT_READY` and
`Final_Recommendation_Status=NOT_READY`. Strict supplier cost and TLC amounts are
null/NaN. The existing costing function rejects this unregistered scenario.
Existing KPI and authoritative recommendation safeguards are unchanged and tested
to withhold readiness from the incomplete evidence.

Do not send the supplier-only snapshot to inventory availability or holding-cost
calculations: it has no customer consumption or time-integrated inventory states.
Do not interpret requirement quantities as completed customer deliveries. No
customer shipment proxy or document-provenance safeguard has been changed.

## Before production activation

- Obtain explicit client and adviser confirmation of direct imports despite the
  earlier Manila-first clarification. Confirm eligible supplier/product/hub lanes,
  ports, customs routing and whether direct means bypassing Manila warehouse.
- Supply approved actual lane freight/timing evidence, cost boundaries, shipment
  consolidation/MOQs, receiving costs and executable freight calculation rules.
- Approve supplier selection and net replenishment policies, review cadence,
  opening inventories, opening coverage and any pre-horizon pipeline/backorders.
- Define customer fulfillment/fallback and emergency-transfer policies for products
  without direct lanes. The component blocks missing eligibility instead of
  inventing redistribution or fallback rules.
- Integrate supplier events with customer demand consumption and the existing
  FIFO/backorder/delivery paths, preserving customer costing provenance, weekly
  forecasts, geographic allocations and all KPI definitions.
- Implement inventory-state duration tracking and complete supplier/shipment
  costing without transfer-rate substitution. Revalidate comparable cost because
  supplier inbound is no longer automatically common between scenarios.
- Supply measured resource capacities/busy times; retain strict TLC and final
  recommendation gates until all required evidence is validated.
- Separately review production registration, run/version provenance, isolated
  output locations and explicit activation controls. Historical results and
  frontend diagrams remain unchanged in this phase.

## Tests

From `backend`, using the project's installed Python dependencies:

```
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest \
  analytics.simulation.tests.test_direct_supplier_hub_engine \
  analytics.simulation.tests.test_direct_supplier_hub_contract \
  analytics.simulation.tests.test_engine \
  analytics.simulation.tests.test_validation \
  analytics.simulation.tests.test_customer_delivery_provenance \
  analytics.simulation.tests.test_weighted_evaluation \
  tests.test_governed_assumptions
```

Only synthetic unit-test simulations, in-memory calculations and temporary
fixtures are used. Never run production preparation/forecast/simulation/import
pipelines to validate this component.
