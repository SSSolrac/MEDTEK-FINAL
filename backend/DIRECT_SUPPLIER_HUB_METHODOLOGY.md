# Phase 2D: methodology alignment and isolated inbound costing

## Status and scope

The proposed topology remains **INACTIVE**, disconnected from production runners.
No production forecasting, operational simulation, dataset rebuild, import or
frontend change is part of this work. All evaluated rates, manifests and approval
references are synthetic test fixtures, not MedTek facts or approvals.

Centralized remains Supplier -> Manila -> Customer. The proposed decentralized
alternative allows Supplier -> Manila and designated regional hubs -> Customer.
The earlier client clarification supported Manila-first replenishment; approval
of that current operation does not approve direct regional imports.

## A. Side-by-side methodology audit

Paths below are relative to the repository. Primary evidence is
`backend/analytics/simulation/engine.py`,
`backend/analytics/simulation/direct_supplier_hub_engine.py`,
`backend/analytics/simulation/direct_supplier_hub_fulfillment.py`, and
`backend/analytics/simulation/kpi.py`.

| Topic | Existing engine | Phase 2C direct workflow | Phase 2D resolution / remaining boundary |
|---|---|---|---|
| Demand periods | `_prepare_demand()` keeps eligible rows with quantity > QTY_EPS, then derives its date window. | Phase 2B keeps the supplied window; positive requirements retain Product/Region/Week and original hub shares. | Keep existing zero/dust endpoint and precision blockers; never silently shift dates or change allocations. Canonical material-workload hashes and observed arrival totals are checked across the pair. |
| Horizon | Last material forecast week + seven days; event queue drains beyond it. Availability clocks cap at this fixed horizon. | Same horizon and drain convention, with explicit mismatch blocker. | Pair validator requires identical origin/horizon and tracked state-days. Completion and final balances may occur after inventory measurement ends; disclosed rather than changing KPI definitions. |
| Order creation | One synthetic Order_ID per Product/Region/Week; hub split retains logical identity. It is not a physical shipment. | Tuple-derived Order_ID; Requirement_ID additionally identifies hub. | IDs need not have identical text. Observed logical order counts and Product/Region/date quantities must match, with no duplicate allocation rows. |
| Demand quantities | Same weekly regional forecast workload; current decentralized map can split Mindanao. | Phase 2B expands the same approved shares; missing lane/stock state blocks rather than reassigning demand. | No forecasting or allocation code changes. Pair checks use actual arrival and logical-order records as well as construction-time hashes. |
| Customer transit | `_customer_delivery_mode()` geography proxy selects mode; `_sample_lead_time()` samples supplied client ranges (runtime defaults exist in legacy code). | Approved fixed route durations and mode were mandatory. | New explicit opt-in LEGACY_CLIENT_RANGES reuses the actual legacy scheduling/sampling methods and supplied rules. No runtime fallback is allowed in this path. Fixed-route Phase 2C remains supported but is blocked from claiming alignment with the sampled baseline. |
| OTIF | Original demand through completed delivery; threshold is upper bound of selected client range, a model proxy rather than a contractual SLA. | Same formula, explicit fixed deadline supplied per route. | Aligned mode uses identical upper-bound rule. Geography proxy requires its own explicit approval; it is never relabeled as a client per-order routing instruction. |
| Same-time priority | Central forecast import receipts are registered before customer demand. Monthly transfer receipts are a separate legacy decentralized behavior. | Explicit RECEIPTS_BEFORE_DEMAND or DEMAND_BEFORE_RECEIPTS. | Pair alignment to Centralized requires RECEIPTS_BEFORE_DEMAND. Other isolated policies remain available but fail the comparison gate. No epsilon delays or date shifts. |
| Stockouts | Original logical shortages reconstructed from immediate FULFILLMENT; split hubs recombine. Later recovery does not erase a stockout. | Reuses the same consumption/logging/KPI routines. | No definition change. Tests retain original shortage counts after all backorders clear. |
| FIFO | Customer backorders retain original ID, demand day, region, remaining quantity and hub. Receipts release them FIFO. | Same legacy recovery routine, called after direct supplier receipt into shared stock. | No formula/queue change. No anonymous opening backorders, lost sales, cancellation or emergency redistribution is inferred. |
| Partial fulfillment | Flag controls immediate fill; later FIFO recovery can still release partial quantities. | Same behavior. | Flag must match across the comparison. This is not an all-or-nothing backorder policy; a different policy requires approval and separate implementation. |
| Availability | Positive-on-hand Product/Hub state-days / tracked state-days; quantities integrate over time. | Same clocks, updated before both receipts and consumption. State sets depend on supplied opening states. | Same day denominator per state; topology-specific state counts require explicit approval. Do not force equal physical states or treat availability as one minus stockout rate. |
| Opening inventory | Forecast-driven initialization proxy: Manila import coverage and regional target coverage; current decentralized also uses centralized upstream Manila buffer. | Explicit opening balances and planning-only coverage; no automatic buffer generation. | These are not equivalent assumptions. Require scoped approval of actual state sets/opening balances and supply plans; do not manufacture common stock. |
| Replenishment | Forecast-driven 60-day Supplier->Manila plan; current satellites use monthly Manila transfers and target coverage. | Explicit approved destination orders; processing + transport + customs per selected lane. | The topology intentionally differs. No new review frequency, supplier allocation rule, pre-horizon pipeline or emergency-transfer policy is invented. |
| Unmet orders | OTIF denominator includes all original logical orders; lead-time mean includes only orders delivered in full. | Same helpers; explicit complete supplier plans normally clear all backorders after draining. | Treatment is unchanged, but completion fractions can differ. Report completion counts alongside the conditional lead-time mean. Never turn missing completion time into zero. |

### Effects on the seven KPIs

| KPI | Methodological sensitivity and retained definition |
|---|---|
| Total Logistics Cost | Different supplier destinations invalidate common inbound cancellation. Different opening stock/integrals affect holding; different states affect facility/receiving costs. A component estimate is not TLC; all unresolved required layers still block it. |
| Delivery Service Level / OTIF | Transit distribution, deadline basis, original waiting time and logical-order denominator must match. A looser deadline must not be introduced to make one model pass. |
| Lead Time | Mean demand-to-final-delivery time among fully delivered logical orders. Receipt timing, FIFO and stock policy affect waiting; unfinished orders are excluded from this mean but not OTIF. |
| Stockout Occurrence | Original logical immediate shortages; same demand and same-time priority are necessary. Counting split CDO/Davao rows separately would bias the result and remains prohibited. |
| Product Availability | Time with on-hand > tolerance, divided by tracked state-days. Stock state sets and fixed horizon need explicit comparison approval. Partial-fill policy can leave physical stock positive while orders wait; this existing distinction remains. |
| Order Fulfillment Rate | Immediate quantity filled / requested quantity. FIFO recovery never retroactively increases it. Opening inventory and receipt-vs-demand priority can change the outcome. |
| Resource Utilization | Busy capacity-time / available capacity-time. Neither direct receipts nor complete service events provide measured capacities. Remains NOT_READY without a defensible denominator. |

## B. Safely resolved differences

`direct_supplier_hub_fulfillment.py` now supports an opt-in delivery method:

```python
simulation = DirectSupplierHubFulfillment(
    **validated_phase2b_inputs,
    fulfillment_policy=approved_fulfillment_policy,
    customer_routes=approved_customer_modes,
    delivery_method="LEGACY_CLIENT_RANGES",
    client_lead_time_rules=supplied_existing_client_rules,
    random_seed=explicit_seed,
)
result = simulation.run_isolated()
```

For this method, customer route rows retain Product_ID, Region, Hub_ID,
Transport_Mode and their source/approval fields. Transit_Days and
On_Time_Threshold_Days must be absent or blank: fixed overrides cannot be silently
ignored. The fulfillment policy additionally needs a nonblank
Customer_Mode_Proxy_Approval_Reference. Modes must match the existing geography
proxy; actual customer rule rows must contain the existing client source/status,
UNIFORM distribution, direct-use flag and supplied AIR/LAND/SEA ranges for both
customer movements. Unknown/changed rules, missing evidence or missing seed block.
No rule is loaded from a production path or inferred from a runtime default.

The legacy customer scheduling, transit sampling, completion, FIFO and KPI
methods are reused. Methodology evidence records the actual delivery method,
seed, workload and customer-rule hashes, flags, priority, origin and horizon.
The existing fixed-route default remains unchanged and independently tested.

`direct_supplier_hub_methodology.validate_methodology_pair()` inspects an already
evaluated Centralized engine and direct result; it does not execute either.
Pass an explicit `comparison_policy` table with:

- Inventory_State_Scope_Approval_Reference
- Opening_Inventory_Approval_Reference
- Replenishment_Plan_Approval_Reference
- Random_Streams_Policy = INDEPENDENT_STREAMS_SAME_DISTRIBUTION
- Evidence_Source, Approval_Status=APPROVED, Approval_Reference, Approved_By

It checks workload equality, actual arrival quantities/periods/identities, logical
order denominators, timestamps, client-rule hashes, partial/FIFO rules, same-time
priority, delivery/waiting/deadline arithmetic and inventory measurement horizon.
Passing means ALIGNED_FOR_ISOLATED_EVALUATION only. Production readiness remains
NOT_READY. Inventory approvals must bind actual input versions; a nonblank string
does not prove source authenticity or adviser approval.

Equal seeds do not imply identical random draws by order: release order, modes
and backorder fragmentation differ across networks. Shared distributions are
aligned; independent-stream replicated evaluation and uncertainty reporting still
require an approved experiment design. No common-random-number benefit is claimed.

`comparable_cost._common_supplier_inbound()` now rejects any non-Manila supplier
movement before comparing Manila workloads. It also rejects relabeling the direct
topology as legacy DECENTRALIZED. Matching a Manila subset cannot hide additional
regional freight. The strict cost fields and correct existing Manila-first results
are preserved; no new cost is inserted into the old cancellation calculation.

## C. Remaining MedTek/adviser decisions

Confirm actual direct-import feasibility and lane/product eligibility despite
the earlier Manila-first clarification. Approve the geography proxy for this
proposed comparison, horizon treatment, same-time priority, partial-fill/FIFO
semantics, explicit opening balances and state sets, net supply schedules and
random-stream/replication design. Approve a different method separately if actual
customer SLAs or stochastic distributions differ from current client ranges.

Fallback/emergency transfers, stock reservations, lost sales/cancellation,
nonzero opening pipelines/backorders and incompatible zero-demand endpoints
remain blocked or unsupported. No unknown policy is converted to zero/no cost.

## D. Cost-source audit and findings

| Cost layer | Actual source lineage and calculation | Limitations |
|---|---|---|
| Supplier -> Manila freight | `data/model_ready/forwarder_brokerage/Forwarder_Brokerage_Landed_Costs_2021_2025.xlsx` -> `forwarder_brokerage_preparation.load_and_clean()/build_inbound_cost_reference()` -> `data/outputs/forwarder_brokerage/INBOUND_COST_REFERENCE.csv` -> `SIM_INBOUND_COST_REFERENCE.csv`. `costing._supplier_inbound_cost_status()` intentionally returns unresolved. | Aggregates group mode/forwarder/cargo, not approved supplier-origin/destination shipments. Supporting landed components cannot be inserted without resolving overlap. |
| Supplier -> regional hub freight | Phase 2A explicit supplier/lane/product inputs, Phase 2B/2C order/receipt events; new isolated manifests and structured cost rules below. | No approved production lane rates/manifests were inferred from existing transfer data. New component is not connected to strict TLC or runners. |
| Manila -> hub transfers | `data/model_ready/stock_transfer/STOCKTRANSFER_MODEL_READY_FINAL.xlsx` -> `stock_transfer_preparation.build_route_parameter_master()` -> `data/outputs/stock_transfer/ROUTE_PARAMETER_MASTER.csv` -> SIM route master. `costing._stock_transfer_cost()` matches transfer origin/destination/mode and applies weighted historical route costs per dispatch. | Domestic transfer evidence only. Never a direct supplier import rate. Historical dispatch counts also do not establish future physical consolidation. |
| Manila/hub -> customers | `data/model_ready/3pl/Consolidated_3PL_Billing_Historical.xlsx` (configured first available workbook, with legacy alternatives) -> `3pl_billing_preparation.build_route_cost_reference()` -> `3PL_ROUTE_COST_REFERENCE.csv` -> SIM route master. `_customer_delivery_cost_proxy()` consolidates Order/Product/Region/Hub/Mode fragments, then pools origin/mode references, with broad destination region for SEA. | Still provisional. Document categories/route-provider provenance and logical-shipment suitability need review; sales documents are not automatic proof of customer shipment purpose. |
| Customer LAND fallback | Prepared `data/outputs/2go/2GO_RATE_REFERENCE.csv`, land group map, shipping weights and port-cluster geography. `costing._two_go_land_delivery_fallback()` applies the prepared weight card only when historical LAND references are absent. | Existing 2GO weight diagnostics, residual bounds and provisional shipment model remain unchanged. Not an import-freight fallback. |
| Holding | `SIM_PRODUCT_MASTER.csv` from prepared product master with purchase-invoice cost recovery, `SIM_ASSUMPTION_REGISTER.csv`, and time-integrated inventory snapshots. `_holding_cost()` = average inventory value * approved annual rate * horizon/365. | Missing positive unit values or unapproved holding rate remain blockers; final stock is not a substitute for the integral. Purchase/landed cost inclusion needs review before adding inbound costs. |
| Facility/payroll | `data/model_ready/simulation/SIM_OPERATING_COST_INPUT.csv` -> `build_operating_cost_reference()` -> `SIM_OPERATING_COST_REFERENCE.csv`. Monthly reference *12/52 gives weekly cost, scaled to horizon. `_facility_cost()` uses direct-use rows for modeled hubs. | Manila employee baseline is checked explicitly; missing payroll is not zero. Gas/vehicle maintenance stay supporting unless direct use is approved, preventing overlap with freight. |
| Other logistics | `costing.build_cost_summary()` keeps separately approved components within explicit cost boundaries. | Forwarder/brokerage/fleet support are not silently inserted. Existing zero for no separate approved other component is not evidence that missing required import costs are zero. |

All data paths above are under `backend/`. The read-only reference review found:

- 58 inbound reference rows, all Direct_TLC_Use_Flag=False, in both prepared and
  simulation inbound references. None establishes an approved destination lane.
- 69 transfer-reference rows and 57 historical billing-reference rows; the 126-row
  SIM route master contains TRANSFER_REPLENISHMENT and DELIVERY_FREIGHT only.
- Stored 3PL/SIM route reference headers lack newer Phase 1 document-provenance
  fields. Existing code explicitly treats missing provenance as missing; these
  historical artifacts were not regenerated or upgraded in place.
- 25 operating reference rows: 17 direct-use and eight supporting rows. Flags do
  not establish complete payroll or incremental scenario cost coverage.

These observations describe the files inspected, not new validated rates or
approval of old cost references.

## Isolated supplier inbound costing contract

`direct_supplier_inbound_costing.build_direct_supplier_inbound_cost()` accepts the
unchanged Phase 2A contract inputs plus `events`, `shipments`, `manifest_lines`
and `costing_rules`. Any blocker withholds the entire component amount; no partial
subtotal is presented as a complete import cost. Input frames are never modified.

### `shipments` (`SHIPMENT_COLUMNS`)

Shipment_ID, Lane_ID, Supplier_ID, Supplier_Origin_ID, Receiving_Hub,
Transport_Mode, Receipt_Day, Freight_Charge_Reference, Manifest_Evidence_Source,
Approval_Status, Approval_Reference, Approved_By.

Shipment_ID and Freight_Charge_Reference must each be unique. Each manifest needs
dedicated supplier evidence and explicit approval. Header origin/destination/mode
must match its validated lane; receipt day must match all linked receipt events.
These may be approved proposed scenario manifests, not necessarily historical
invoices, but their evidence must explicitly justify consolidation and count.

### `manifest_lines` (`MANIFEST_COLUMNS`)

Shipment_ID, Supplier_Order_ID, Quantity. Each pair must be unique. Quantities
must be finite positive, sum exactly to each validated supplier receipt and cover
every and only supplied supplier order. Multiple orders can consolidate into one
shipment only on the same lane and receipt day. Splitting one order into multiple
physical shipments requires distinct manifests/charge references, exact quantity
conservation and the same supported arrival time; other arrival splits require
an explicit expanded event model.

### `costing_rules` (`RULE_COLUMNS`)

One row per used lane:

| Field | Required supported value / evidence |
|---|---|
| Lane_ID | Exact Phase 2A lane; no transfer alias. |
| Freight_Calculation_Rule | FLAT_PER_SHIPMENT; lane rate unit must be PER_SHIPMENT and currency PHP. |
| Boundary_Cost_Calculation_Rule | FIXED_PER_SHIPMENT, explicitly approving duties/brokerage/receiving amounts on that basis. |
| Shipment_Count_Basis | EXPLICIT_MANIFEST_SHIPMENTS; order/event counts are never assumed to be physical shipment counts. |
| Cost_Source_Type | SUPPLIER_FREIGHT_INVOICE or APPROVED_SUPPLIER_QUOTE. |
| Evidence_Source | Dedicated supplier-lane source. Recognizable transfer, generic inbound-landed aggregates and customer billing summaries are inadmissible. |
| Lane_Rate_Evidence_Source | Must match the actual Phase 2A lane's Evidence_Source; unrelated quote approvals cannot silently price that lane. |
| Component_Currency | Explicit currency of duties/brokerage/receiving/tax fixed amounts; must match lane freight currency (PHP here). No conversion is inferred. |
| Tax_Boundary, Tax_Cost, Tax_Evidence | Explicit SEPARATE / INCLUDED_IN_FREIGHT / INCLUDED_IN_PRODUCT_COST / NOT_APPLICABLE. Separate amounts must be finite nonnegative; others must be blank, with evidence. No tax rate is invented. |
| Product_Cost_Included_Components_JSON | Explicit list from FREIGHT/DUTIES/BROKERAGE/RECEIVING/TAX; [] explicitly means none. Must agree with component boundaries. |
| Landed_Cost_Review_Status | APPROVED_NO_OVERLAP. |
| Landed_Cost_Review_Reference | Must identify the same reviewed lane boundary referenced by Phase 2A. |
| Approval_Status, Approval_Reference, Approved_By | APPROVED, explicit source reference and approver; scope must be covered by actual client/adviser approvals. |

Freight amount is the explicit lane flat rate once per supplied manifest.
Separate fixed duties, brokerage, receiving and tax amounts are added once;
documented included/not-applicable components contribute no additional charge.
An explicitly reviewed inclusion is distinct from substituting zero for missing
data. Separate amounts that overlap product-cost inclusion block execution.

Only this narrow calculation is supported. PER_KG, PER_CBM, PER_CONTAINER,
tier/percentage/value-based rules, FX conversion, unknown surcharges and mixed
arrival-time consolidation remain NOT_READY until separately specified and
implemented. No shipment frequency, chargeable weight, exchange rate or tax is
inferred from demand quantity. Approval references require human verification of
source authenticity/completeness; syntactic validation alone cannot certify it.

The successful component status is VALIDATED_ISOLATED_INBOUND_ESTIMATE. Its
summary still has Topology_Status=INACTIVE, strict TLC=NOT_READY with unknown total,
resource utilization=NOT_READY and final recommendation=NOT_READY. No cost is
automatically merged into Phase 2C results or the old scenario-comparable table.

## E. Files

- Added `backend/analytics/simulation/direct_supplier_hub_methodology.py`.
- Added `backend/analytics/simulation/direct_supplier_inbound_costing.py`.
- Modified only the isolated `direct_supplier_hub_fulfillment.py` for explicit
  optional delivery alignment and methodology evidence; fixed-route behavior stays.
- Hardened `backend/analytics/simulation/comparable_cost.py` to reject heterogeneous
  supplier destinations and direct-topology relabeling as common legacy inbound.
- Added focused `test_direct_supplier_hub_methodology.py` and
  `test_direct_supplier_inbound_costing.py` under simulation tests.
- Added this audit/design document.

The legacy operational engine, KPI formulas, customer-delivery costing, forecasting,
production runners, frontend and historical data/output files remain unchanged.

## F. Verification

From `backend`, using installed project dependencies:

```
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover \
  -s analytics/simulation/tests -t . -p 'test_*.py'
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest tests.test_governed_assumptions
```

This runs the complete simulation unittest suite, including preserved Phase 1,
2A/2B/2C and isolated regression fixtures. No production pipeline is invoked.
Tests cover method/rule/period identity, timing/deadlines, FIFO/partial behavior,
stockout/availability, approved shipment costing, missing/unsupported inputs,
landed overlap, duplicates/consolidation, unchanged legacy behavior and readiness.

Final verification: **189 simulation tests and 11 governed-assumption tests passed
(200 total)**, including 30 new focused tests. Syntax/whitespace checks passed.
The installed FastAPI/Starlette test-client dependency emitted a deprecation
warning; it caused no failures and dependencies were not changed in this task.

## G. Phase 2E requirements

Obtain actual client/adviser confirmations and data described above, select and
approve the paired experiment design, review product/landed overlap and physical
shipment conversion, and extend unsupported costing methods only with actual
evidence. Reconcile missing historical provenance in isolated references rather
than overwriting completed outputs. Validate incremental facility/payroll and
resource capacity data. Strict TLC and weighted recommendation remain unavailable
until every required layer is supported; no provisional subtotal substitutes.
Equivalent approved Centralized supplier-shipment costing is also required before
comparing monetary outcomes; the new estimator only accepts the isolated proposed
scenario and cannot silently approve the legacy unresolved inbound component.

Any later production registration, imports, run provenance/storage, frontend
changes or activation controls require separate work. Phase 2D does not activate
the proposed network or choose a winner.

## H. Production-data preservation

No sales, forecast, allocation, dataset or historical output is written. The
verification process hashes protected data/output/archive, forecasting and frontend
files before/after the full tests, with the temporary manifest outside the repo.
All **603 protected files** matched the recorded SHA-256 snapshot.
No commit or push is performed automatically.
