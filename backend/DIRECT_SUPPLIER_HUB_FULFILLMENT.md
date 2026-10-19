# Phase 2C: isolated direct supplier-to-hub fulfillment

## Scope

`analytics.simulation.direct_supplier_hub_fulfillment.DirectSupplierHubFulfillment`
connects the Phase 2B supplier process to customer demand, inventory consumption,
stockouts, FIFO backorders and customer delivery. The scenario remains
`PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB`, topology
`SUPPLIER_DIRECT_TO_HUB`, **INACTIVE**. Direct regional replenishment is a proposed
alternative requiring explicit client/adviser approval despite the earlier
Manila-first clarification. No production activation or new approval is inferred.

No existing engine, Phase 2A/2B module, forecast, regional allocation, costing,
KPI formula, recommendation, production runner, dataset, historical output or
frontend diagram is changed. New code has no file readers/writers or production
entry point. Only controlled synthetic fixtures have been evaluated.

## Reused mechanisms

- Constructing the internal supplier component invokes the unchanged Phase 2B
  validation and therefore the complete Phase 2A lane/evidence/approval contract.
- The unchanged Phase 2B supplier order generator logs one order, waits the lane's
  processing/transport/customs durations and receives at its exact destination.
- A mapping view connects supplier balances to the same `InventoryState` objects
  used by the legacy `_process_customer_demand()`,
  `_fulfill_inventory_backorders()` and `_complete_customer_delivery()` methods.
  There is no second physical stock ledger or post-hoc replay of supplier results.
- Existing availability clocks integrate actual on-hand balances before each
  receipt, immediate consumption and backorder release.
- The legacy constructor and `run()` are not used: those would create Manila
  upstream buffers, forecast imports and monthly transfers. The internal customer
  kernel initializes only explicit Phase 2B opening states; its legacy `run()` and
  the integrated supplier's standalone `run_isolated()` are explicitly blocked.

## Inputs and API

Pass every Phase 2B input unchanged: `config`, `lanes`, `supplier_origins`,
`product_master`, `demand`, `hub_region_map`, `supplier_orders`,
`opening_inventory`, `opening_coverage`, `execution_evidence`, and optional
`product_groups`/`assumption_register`. See the Phase 2A/2B documents for schemas.
There are no production-file defaults or inferred values.

Two additional DataFrames are mandatory:

### `fulfillment_policy`

Exactly one row. `POLICY_COLUMNS` is the authoritative schema:

| Field | Required input / supported scope |
|---|---|
| `Allow_Partial_Fulfillment` | Explicit boolean. Uses the existing immediate-fill semantics. |
| `Backorder_Policy` | Explicit `FIFO`. Lost sales, cancellation and anonymous opening backorders are unsupported. |
| `Inventory_Allocation_Policy` | Explicit `SHARED_PRODUCT_HUB_FIFO`: physical stock is shared within Product/Hub; existing backorder recovery assigns FIFO. |
| `Opening_Coverage_Policy` | Explicit `PLANNING_ONLY`: opening coverage offsets planned supplier quantities, not physical per-order reservations. |
| `Missing_Eligibility_Policy` | Explicit `BLOCK`. Missing direct lanes/stock states are not reallocated to Manila. |
| `Emergency_Transfer_Policy` | Explicit `DISABLED`. No Manila-to-hub or cross-hub emergency replenishment. |
| `Same_Day_Event_Priority` | Explicit `RECEIPTS_BEFORE_DEMAND` or `DEMAND_BEFORE_RECEIPTS`. There is no default. |
| `Evidence_Source`, `Approval_Status`, `Approval_Reference`, `Approved_By` | Nonblank evidence/reference/approver and exact `APPROVED` status. Must be covered by both topology approvals and actual execution-input scope. |

Unsupported policies or missing values block construction. Choosing the only
supported policy value does not constitute client approval; reviewers must inspect
the cited evidence and confirm that it applies to this proposed alternative.

### `customer_routes`

`CUSTOMER_ROUTE_COLUMNS` requires exactly one row for every demanded
Product/Region/Hub combination:

| Field | Required input |
|---|---|
| `Product_ID`, `Region`, `Hub_ID` | Exact keys from the original allocated workload; no duplicate, missing or unused routes. |
| `Transport_Mode` | Explicit AIR, SEA or LAND; no geography proxy is silently copied. |
| `Transit_Days` | Explicit finite positive deterministic customer transit duration in days. No default domestic/import transit range. |
| `On_Time_Threshold_Days` | Explicit finite positive deadline measured from original demand arrival through delivery completion. It is not extended by backorder waiting. |
| `Evidence_Source`, `Approval_Status`, `Approval_Reference`, `Approved_By` | Nonblank evidence/reference/approver and exact `APPROVED` status. |

This implementation supports supplied deterministic transit durations only. A new
stochastic distribution/mode-selection rule requires separate approval and code.
An approved deadline shorter than transit is permitted and produces late deliveries;
the validator does not change thresholds to make a scenario pass.

```python
simulation = DirectSupplierHubFulfillment(
    **validated_phase2b_inputs,
    fulfillment_policy=supplied_policy,
    customer_routes=supplied_customer_routes,
)
result = simulation.run_isolated()
# In-memory only:
events = result.events
inventory = result.inventory
kpis = result.kpi_summary
limitations = result.methodology_notes
```

Constructed inputs are copied into validated plans/states. Subsequent changes to
caller DataFrames do not change the scheduled evaluation. A one-shot guard rejects
repeat execution rather than creating another set of demand/orders/receipts.

## Event flow

1. Validate Phase 2A evidence and approvals; validate Phase 2B explicit orders,
   opening inventory and opening coverage. No automatic ordering policy is added.
2. Reuse the original Product/Region/Week quantities and existing approved
   allocation shares. Derive the same Phase 2B destination requirements. Neither
   forecasts nor regional/hub shares are edited or renormalized.
3. Schedule each validated supplier order once, using Phase 2B's existing process.
4. Schedule each allocated requirement once at its original forecast week.
   Splits across CDO/Davao retain separate Requirement_IDs but share one logical
   customer Order_ID. Forecast records are not claimed to be invoices or physical
   shipments.
5. Consume stock only from that requirement's destination. Record immediate
   FULFILLMENT and original STOCKOUT events using the unchanged customer routine.
   Queue unmet demand with its original order identity/date.
6. Receive supplier stock at that same hub, without Manila deduction. The shared
   on-order balance decreases and on-hand increases; FIFO backorders are released
   using the unchanged legacy routine. Demand/shortage events never place more POs.
7. Schedule customer completion using the supplied route transit and deadline,
   preserving original demand day, release day, waiting time and logical order ID.
8. Drain all events, close availability clocks at the common forecast horizon and
   reconcile every destination, supplier order and demand requirement.

SimPy event priorities implement the explicit same-day policy. No epsilon delays
or timestamp shifts are introduced. A same-day receipt can affect immediate fill
without changing the demand date or necessarily changing final delivery/OTIF.

## Conservation and duplicate guards

- Phase 2B requires supplier orders plus explicit opening coverage to equal each
  original destination requirement; duplicate demand/order IDs and excess supply
  remain blockers.
- Opening inventory, opening on-order and opening backorder values remain
  mandatory. Nonzero pre-horizon pipelines/backorders still require unavailable
  schedules/identities and block execution rather than being invented.
- For each Product/Hub: opening stock + supplier receipts = final stock + immediate
  releases + backorder releases. On-hand must not become materially negative.
- For each Product/Hub: demand = releases + remaining backorders; deliveries =
  releases. A full drain under the explicit complete supply plan must clear both
  on-order and backorder balances.
- Every supplier order must have exactly one matching order and receipt event.
  Every destination requirement must arrive once and be delivered in full with its
  original identity. Delivery-fragment identifiers are unique.
- No stock transfer, implicit fallback or additional replenishment process exists.

## KPI compatibility and explicit methodology limitations

Numeric KPI definitions are unchanged. Immediate fulfillment excludes later
recovery; original stockouts remain; customer lead time measures demand through
final completion; OTIF includes backorder waiting. Split hubs recombine into one
logical order. Availability uses tracked Product/Hub state-days, not 100% minus
stockout rate.

The result uses existing KPI helpers. Only the OTIF explanatory note is corrected
for the explicit route inputs; its numeric formula is unchanged. Events retain
route and policy evidence so they are not mislabeled as legacy geography-proxy
or client-range-based decisions.

`result.methodology_notes` explicitly records:

- Legacy customer transit samples mode-specific ranges and uses the selected
  upper range as the deadline. This workflow requires explicit approved fixed
  transit/deadlines. Align these assumptions before comparing scenario results.
- The legacy partial-fulfillment flag controls immediate fill only. FIFO recovery
  may still release partial quantities. This existing behavior is retained. FIFO
  applies to the backorder queue; it is not a new stock reservation system.
- Opening coverage reconciles net supply planning only. Physical inventory is
  pooled by Product/Hub, so a supplier order linked to a future requirement is not
  earmarked for that customer's exclusive use.
- Like the existing engine, events drain beyond the last forecast week, but
  inventory availability/averages stop at the last material forecast week plus
  seven days. Final balances can therefore reflect later receipts/deliveries.

The legacy engine filters numerical dust before establishing its time window;
Phase 2B preserves the supplied window. Zero-demand endpoints that would change
the horizon/order-day origin explicitly block with `DEMAND_WINDOW_ALIGNMENT`.
Sub-tolerance allocated quantities block with `DEMAND_PRECISION_UNSUPPORTED`.
No silent filtering or date shifts are performed. A separately approved policy is
needed for incompatible workloads. Inventory-state sets/availability denominators
also need comparison review; this workflow does not invent missing opening states.

## Cost, readiness and production isolation

Result readiness remains **INACTIVE / NOT_READY** for operational use, strict
TLC, resource utilization and final recommendation. Supplier/customer transport
amounts remain unknown. Deterministic event completion does not approve freight
formulas, shipment consolidation or source-document suitability.

Phase 1 costing code is unchanged. Tests feed integrated delivery fragments into
the existing customer proxy to verify consolidation/document provenance and
provisional status even when the legacy proxy flag is true. Neither this workflow
nor numeric service KPIs automatically approve customer delivery costs. Direct
inbound rates remain separate from domestic transfer references. No capacity or
resource denominator is invented, and no winner is selected.

## Remaining data, decisions and production work

1. Obtain explicit client and adviser approval for actual direct-import lanes and
   the fulfillment policies/customer routes above, with scope tied to actual input
   versions. Current synthetic test references are not MedTek approvals.
2. Supply actual opening stock/coverage, supplier ordering schedules/selection,
   import processing/transit/customs evidence and approved customer transit/SLAs.
3. Resolve unsupported policies if required: emergency transfers, fallback for
   products lacking lanes, per-order reservations, cancellations/lost sales,
   stochastic customer transit, pre-horizon pipelines and opening backorders.
4. Align centralized and proposed decentralized comparison assumptions: workload,
   horizon, opening stock, delivery timing/deadlines, event priority and stock-state
   denominators. Differences must be disclosed rather than tuned to favor a model.
5. Implement and validate executable direct inbound and receiving costs, landed-cost
   overlap handling and physical shipment conversion. Reassess common-inbound cost
   cancellation because the networks differ. Preserve Phase 1 provenance gates.
6. Validate resource measurements, strict TLC and recommendation requirements.
7. Separately review production registration, versioned run provenance, activation
   controls and isolated output storage. Keep existing outputs and diagrams intact.

## Verification

Focused suites use synthetic in-memory simulations and temporary fixtures only:

```
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest \
  analytics.simulation.tests.test_direct_supplier_hub_fulfillment \
  analytics.simulation.tests.test_direct_supplier_hub_engine \
  analytics.simulation.tests.test_direct_supplier_hub_contract \
  analytics.simulation.tests.test_engine \
  analytics.simulation.tests.test_validation \
  analytics.simulation.tests.test_kpi \
  analytics.simulation.tests.test_customer_delivery_provenance \
  analytics.simulation.tests.test_weighted_evaluation \
  tests.test_governed_assumptions
```

Do not run production preparation, forecasting, simulation or imports for testing.
