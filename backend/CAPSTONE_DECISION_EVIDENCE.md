# Capstone decision evidence

This extension is in-memory only. It neither rewrites frozen datasets nor
registers the direct-import topology with a production runner. Existing KPI
formulas, manuscript weights, forecasting and customer-cost provenance gates
remain in force.

The optional [PROSPECTIVE_COST_V1 contract](PROSPECTIVE_COSTING_CONTRACT.md)
adds a separately validated full conditional scenario TLC and an explicitly
scoped conditional seven-KPI evaluation. It does not promote strict TLC or
operational recommendation readiness. Conditional preference can now become
reachable with complete prospective inputs and versioned, input-bound acceptance;
the actual MedTek input gaps below remain unresolved.

## Evidence recovery

`services.capstone_evidence.recover_existing_inputs(data_directory)` reads the
existing cleaned 3PL transactions, frozen simulation product/route tables and
`ProductMaster_MODEL_READY_FINAL.xlsx`, sheet `PRODUCT_MASTER_MODEL_READY`.
It returns recovered **copies** and an aggregate audit. It never saves them.
Callers must explicitly use those returned tables for controlled evaluation;
existing frozen CSV files are intentionally unchanged.

`recover_evidence(tables)` is also applied by isolated capstone costing. Optional
explicit inputs are `billing_transactions` (the cleaned transaction schema) and
`product_cost_reference` (Product Master fields `New Product Id`, `UOM`,
`Landed Cost`, `Landed_Cost_Status`). No production source is implicitly loaded
into an API fixture.

Product lineage requires an unambiguous exact Product/UOM and equal positive,
VALID landed cost. It restores `Cost_Source`, never changes a cost amount or
promotes a readiness flag. Generic ready purchase prices without PHP currency
are blocked for costing, preserving the product and all demand.

3PL evidence requires matching origin, destination, mode, provider, shipment
count and median. A single binary ULP is permitted for CSV/median representation;
this is not currency rounding. Six document-provenance fields are recovered.
Sales-only, transfer-only, mixed and unclassified counts stay separate. Existing
rates stay unchanged, and every recovered review status remains REVIEW_REQUIRED.
This does not establish shipment purpose, shipment conversion, billing currency
or a validated customer-delivery rate. Stale/conflicting references stay blocked.

The existing `input_reuse` switches remain the only way to reuse policy opening
balances and the documented 60-day Manila total. Opening stock is a policy proxy;
Manila timing never supplies missing regional-import timing. No supplier or
purchase field is reinterpreted as an order, receipt or shipment identifier.

## Decision contracts

The authenticated paired API now returns `Decision_Evidence` with the seven
weighted evidence records, raw paired service deltas, financial components,
actual opening/supplier-plan source references, actual input fingerprints,
order-completion diagnostics, conditional preference and sensitivity blockers.
Financial components include aggregate subtotals as diagnostics; consumers must
not sum every displayed column because subtotals and components overlap.

An optional `decision_rules` table contains exactly one `Rule_JSON` string. It
must satisfy the existing seven-criterion scorer: unchanged weights/directions,
all seven finite, correctly unit-labelled supported inputs, and documented
APPROVED common fixed scales. Benchmark labels are not normalization approval.
Missing evidence is never reweighted. Two-scenario min-max is prohibited.

Lead time uses completed logical orders only; OTIF uses all logical orders.
Incomplete-order counts disclose selection risk without changing formulas.
The existing stockout scoring criterion is STOCKOUT_EVENT_RATE (5%); logical
stockout occurrence count remains visible separately. Order fulfillment retains
its existing immediate-release definition. Resource evidence must bind each
receiving hub, workload and reporting window, have approved positive capacity
time, valid busy time and finite aggregate denominators.

A `decision_acceptance` row can permit a **conditional** preference only when:

- All seven existing evidence gates and fixed-scale scoring are already READY.
- Actual paired methodology is aligned.
- `Central_Inputs_SHA256` and `Direct_Inputs_SHA256` match the actual pair.
- `Status` is `ACCEPTED_FOR_SCENARIO_ANALYSIS`; `Assumptions_Reference`,
  `Acceptance_Reference` and `Accepted_By` are nonblank.
- `Incomplete_Order_Lead_Time_Accepted` is an explicit boolean true if incomplete
  orders exist.

No provisional subtotal, proxy capacity or unsupported cost is promoted to READY
for conditional scoring. With the current evidence gaps, conditional preference
also remains NOT_READY. Strict TLC and final recommendation remain NOT_READY;
a conditional label never changes verified operational readiness.

## Sensitivity

Optional `sensitivity_cases` contain one row per supported cost dimension:
`INBOUND_FREIGHT`, `CUSTOMER_DELIVERY_COST` or `HOLDING_COST`. Required fields:
`Range_Min`, `Range_Max`, `Parameter_Unit`, `Delta_Intercept_PHP`,
`Delta_Slope_PHP_Per_Unit`, `Evidence_Source`, `Acceptance_Reference`, paired
input hashes, `Status=ACCEPTED_FOR_SCENARIO_ANALYSIS`, and
`Cost_Boundary=COMPLETE_PAIRED_LOGISTICS_COSTS`.

The explicitly accepted affine model is:

`Delta_PHP(x) = intercept_PHP + slope_PHP_per_unit * x`

Positive delta favors Centralized on cost; negative favors proposed
Decentralized. A nonzero slope gives threshold `-intercept/slope`, reported only
inside the supplied finite nonnegative range. Boundary ties are not reported as
strict preference reversals. Flat and nonfinite cases are handled explicitly.
For holding-rate analysis, a defensible slope is the difference in inventory
value-days divided by 365; it must be supplied with supporting evidence, not
invented. These equations are accepted analytical scenario inputs, not verified
operational evidence. They never establish an overall weighted winner.

Optional `scoring_sensitivity` rows contain unique `Variant_ID`, `Rule_JSON`,
`Acceptance_Reference` and actual paired hashes. They re-score the unchanged
seven KPI values on alternate accepted fixed scales using the existing scorer.
Both baseline and variant must be complete to report a preference switch;
weights remain unchanged. There are no automatically generated bounds.

Supplier lead-time and resource-capacity sensitivity require validated paired
response experiments at explicitly supported input settings. This extension
reports those requirements rather than claiming linear service responses or
running additional simulations. Missing ranges and response evidence remain
explicit blockers for all six sensitivity dimensions.

## Remaining external evidence

Regional supplier timing and shipment plans; reconciled supplier inbound costs
and landed-cost boundaries; customer shipment conversion, weights and document
review; missing product costs/currency and holding-rate approval; complete
facility/payroll scope; workload/window-bound capacity and busy time; accepted
normalization scales and assumption references; and supported sensitivity
ranges/response evidence are still required where absent. Recovering lineage
alone does not resolve those blockers or authorize a final recommendation.
