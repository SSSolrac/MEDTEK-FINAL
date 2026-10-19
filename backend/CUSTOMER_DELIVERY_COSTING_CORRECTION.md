# Customer-delivery costing correction — 18 October 2026

The correction preserves historical prices and simulation quantities while making
document provenance traceable and preventing the provisional-cost flag from
granting methodological approval. It does not establish physical shipment counts.

Files changed:

- `analytics/data_preparation/billing_provenance.py`: shared document classifier
  and additive evidence-column schema. Recognizes whole-word sales invoice/order
  and transfer descriptions, combined descriptions, capitalization, whitespace,
  punctuation, `Sales Invioce`, and `Tranfer Order`. Missing or unknown descriptions
  remain `OTHER_OR_UNCLASSIFIED`.
- `analytics/data_preparation/3pl_billing_preparation.py`: exposes the reusable
  classifier, annotates newly prepared transactions, and adds four category counts,
  a sales-only billing median, and a review status per eligible route/provider
  group. Eligibility, duplicate handling, all original statistics, and aggregation
  weights are unchanged. A sales-only median is diagnostic and never replaces the
  original median. Even sales-only evidence requires suitability review.
- `analytics/data_preparation/simulation_input_builder.py`: carries the six
  evidence fields into `DELIVERY_FREIGHT` rows of `SIM_ROUTE_PARAMETER_MASTER`.
  Legacy references remain consumable with unknown counts/medians and an explicit
  missing-provenance status. Transfer rows have no inferred document counts.
  `Cost_Ready_Flag` retains its numerical-availability meaning.
- `analytics/simulation/costing.py`: historical delivery detail includes JSON
  evidence for individual matched routes/providers, including category counts,
  subset medians and review statuses. Subset medians are not pooled into a new
  price. Delivery detail identifies the logical shipment basis and unvalidated
  conversion. Strict delivery cost stays unavailable; diagnostic amounts remain
  provisional regardless of the legacy flag. Approval flags remain false and
  strict TLC stays `NOT_READY`. Historical matching, arithmetic, and 2GO fallback
  priority, charges and weight diagnostics are preserved. Successful 2GO proxy
  detail is labeled provisional; unresolved-weight statuses remain intact.
- `analytics/simulation/engine.py`: comments clarify the existing demand ID;
  execution and operational KPIs are unchanged.
- `analytics/simulation/runner.py`: corrects help/report wording for the retained
  compatibility flag; it cannot approve costs.
- `analytics/simulation/tests/test_customer_delivery_provenance.py`: 14 focused
  tests using memory and temporary CSV fixtures.
- This report records evidence, limitations, and the future correction boundary.

Validation completed:

- All 91 tests passed across `test_customer_delivery_provenance`,
  `test_costing_2go`, `test_engine`, `test_kpi`, `test_validation`,
  `test_comparable_cost`, `test_recommendation`, and `test_weighted_evaluation`
  under `analytics.simulation.tests`, using the backend virtual environment's
  `python -m unittest` command. These include provisional delivery and strict TLC
  gates, weighted recommendation gates, legacy reference consumption, API mocks,
  reference propagation, and unchanged 2GO arithmetic. No requested test was
  blocked. A dependency deprecation warning from Starlette/httpx was nonfatal.
- Syntax checks passed for all seven changed/new Python files using
  `python -X pycache_prefix=/private/tmp/medtek-customer-cost-pycache -m py_compile`.
- Read-only analysis of the existing prepared transaction CSV reproduced the
  audit: 287 eligible Manila-origin SEA records = 83 sales-only + 97 transfer-only
  + 68 mixed + 39 other/unclassified. Categories reconcile for all 57 routes.
- Running the old and new route-reference functions in memory on the same
  prepared transactions produced exactly equal values for every original column
  across all 57 routes. Existing prices were not replaced by sensitivity values.
- SHA-256 verification confirmed all 195 existing files under `backend/data`
  remained unchanged, with no added or deleted files. This includes raw/model-ready
  datasets, prepared inputs, forecasts, and production simulation outputs. No
  production preparation or simulation pipeline was run.

The workspace and backend have no Git repository metadata, so a fix branch could
not be created. Original versions of all five edited source files were saved in
`/private/tmp/medtek-customer-cost-originals`, alongside the data checksum manifest.
No unrelated source files were edited. Existing output files have not been
retrofitted with new provenance: the code supports it for future controlled builds,
and legacy inputs explicitly report missing provenance in new costing diagnostics.

The remaining shipment-counting blocker is explicit. `_prepare_demand()` filters
eligible positive weekly Product × Region demand; `schedule_all_demand()` assigns
one `Order_ID` to each resulting record. Costing consolidates completed fragments
by `Order_ID × Product_ID × Region × Hub_ID × Transport_Mode` and applies one
historical or fallback charge to each group. This prevents charging individual
fulfillment fragments repeatedly but does not establish one billable shipment per
group. A historical multi-product invoice is not a validated shipment identifier.

MedTek/adviser confirmation is still needed for:

1. Which billing evidence is suitable for customer delivery, what transfer/mixed
   documents mean operationally, and whether any reviewed source subset should
   replace current route references. Document classification alone is insufficient.
2. Reliable physical dispatch/consignment identifiers (such as validated HAWBs),
   their billable charges and coverage, and links to invoice lines/products,
   quantities, fulfillment origins, destinations, modes, and dispatch dates.
3. A validated or explicitly approved way to translate weekly forecast quantities
   into billable shipments, including multi-product consolidation, split dispatches,
   package/chargeable-weight evidence where relevant, and scenario applicability.
   No order frequencies, shipment sizes, weights or conversion factors were inferred.

The smallest future correction is a separate shipment-costing ledger that maps
demand/fulfillment quantities to validated shipment units. Cost each validated
shipment once, including multi-product shipments, while retaining the existing
demand rows and service/inventory KPI calculations. Until such evidence or a
documented client-approved model exists, keep the current values diagnostic.

A future controlled rebuild of provenance references and route inputs, followed
by costing/recommendation recalculation in isolated output paths, is needed to
produce updated artifacts. Existing event logs can support the current proxy's
cost-only recalculation without changing operational simulation results. Physical
shipment costs cannot be corrected numerically until the conversion and reference
suitability are resolved. An operational rerun is not required for these code-only
provenance and safeguard changes. No strict TLC or final weighted recommendation
was promoted to `READY` by this correction.
