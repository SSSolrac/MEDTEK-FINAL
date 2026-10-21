# Current capstone distribution scope

The user clarified the study scope on 2026-10-19. This supersedes earlier
instructions that treated the proposed topology itself as awaiting another
client/adviser approval before implementation or isolated evaluation.

- CENTRALIZED: Supplier -> Manila -> Customer.
- PROPOSED DECENTRALIZED: Supplier -> Manila and designated Regional Hubs -> Customer.
- Eligible regional hubs receive supplier inventory directly, without Manila stock
  deduction or mandatory Manila handling.
- Non-regionally-stocked products can be served by Manila under the documented
  serving assumption, retaining the original regional allocation provenance.

`CAPSTONE_SCOPE_CLARIFICATION_2026_10_19` identifies this instruction. It is a
scenario basis reference, not a fabricated signed client/adviser approval.
The topology is an established capstone requirement. Unsupported inputs and
calculations remain specific validation failures; future-model status is not one.

## Implemented entry points

The existing production runner and historical simulation results remain unchanged.
The FastAPI DSS router now exposes:

- `GET /api/simulation/capstone/readiness`: read-only preparation/status from frozen
  simulation-input CSVs. It does not execute forecasting or simulation.
- `POST /api/simulation/capstone/evaluate`: explicitly supplied controlled inputs;
  isolated direct-import evaluation in memory, with no result persistence.
- `POST /api/simulation/capstone/compare`: the same frozen demand supplied to
  Centralized and the corrected Decentralized workflow, with explicit distinct
  random seeds, actual opening/plan fingerprints and terminal reconciliation.
  It reports KPIs and methodological checks, never a scenario winner.

Evaluation accepts a `tables` object containing record arrays for `config`,
`lanes`, `supplier_origins`, `product_master`, `demand`, `hub_region_map`,
`supplier_orders`, `opening_inventory`, `opening_coverage`, `execution_evidence`,
`serving_policy`, and `client_lead_time_rules`. Optional tables are `product_groups`
and `assumption_register`. Supply `random_seed`; comparison additionally requires
`central_random_seed`. No test fixture values are production inputs.

The config is built with `capstone_config(receiving_hubs)` and identifies the
established scenario basis explicitly. The existing full cost contract recognizes
that basis instead of demanding a new topology signature; every remaining freight,
charge-boundary, lane/product, source and cost-evidence approval check remains.
Historical configurations without this basis keep their existing validation.

## Documented policy reuse

`build_served_requirements()` reads existing required/ready/satellite stocking
flags and explicit policy statuses. A regional required-ready policy keeps the
regional destination. Only explicit `MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE`
classifications permit Manila serving. Unknown, missing or contradictory policies
still fail; absent policies never imply Manila service or regional stocking.

The source forecast, weeks and regional shares are not edited. Split original
allocations that now have the same Product/Region/Week/receiving location are
consolidated for execution, retaining:

- original requirement and hub identities;
- original allocation shares and quantities;
- the existing policy source;
- `DOCUMENTED_NONSTOCKED_PRODUCTS_SERVED_FROM_MANILA` where applicable;
- the current scope reference.

The supplied classification remains the existing fast-moving model proxy where
that is its source. The local readiness service retains its assumption-register reference; the public API exposes aggregate status only;
it does not relabel the nine-active-month proxy as a client-provided numeric cutoff.

Existing immediate partial fulfillment, retained FIFO backorders, shared physical
product/location stock, receipt-before-demand priority, client delivery ranges and
labelled geography mode proxy are reused. The evidence status is
`DOCUMENTED_POLICY_REUSE`, with no invented approver. The models use separate
explicit random seeds; equal seeds are not treated as paired identical draws.

Replenishment quantities/timing and opening balances or documented proxies remain
explicit inputs with source references. The implementation does not silently
translate a Manila-to-hub transfer plan into supplier ordering, choose suppliers,
create initial stock, invent delivery deadlines, or assume receiving capacities.
Known monthly review/two-month target policies can inform those input plans;
missing direct inbound timing cannot be filled from transfer timing.

## Service simulation and financial evidence are separate

The service validator requires a physical supplier origin, designated receiving
location, eligible products/groups, documented source and quantified complete
inbound timing. It accepts explicit processing/transport/customs components or a
positive inclusive total with `Lead_Time_Boundary=PROCESSING_TRANSPORT_CUSTOMS_TOTAL`.
An inclusive total does not create fictitious zero component durations. The
existing `IMPORT` mode abstraction is allowed only with that evidenced total;
specific freight mode/rate evidence remains necessary for costing.

Missing freight, duties or receiving charges do not prevent otherwise valid
physical-flow evaluation. They remain missing, never zero. The strict inbound-cost
validator and all 3PL customer-delivery provenance checks are preserved. Transfer
references cannot replace direct inbound evidence. Strict TLC, resource utilization
and final recommendation remain NOT_READY without their respective evidence.

Capstone evaluation uses exactly the explicit supplier plan. Supply shortfalls
remain FIFO backorders; they do not cause fabricated supplier orders or forced
fulfillment. Overcoverage and duplicate identities still fail. Actual terminal
adapters reconcile customer releases, deliveries/in-transit, backorders, supplier
orders/receipts and physical stock. The previous complete-supply restriction
remains the default for historical isolated-direct fixtures; only the explicit
capstone service path uses retained shortages, matching existing customer behavior.

No seven-KPI formula changes. Mean completed-order lead time remains conditional;
OTIF retains all logical orders; immediate fulfillment is not eventual recovery.
Topology-specific openings and supply opportunities are visible in fingerprints,
not silently made equal. Declared policy reuse and balanced ledgers do not by
themselves prove that a final experimental design is unbiased or financially ready.

## Verified current data preparation

Read-only preparation of the existing inputs produced:

| Measure | Count/value |
| --- | ---: |
| Eligible source demand records | 71,326 |
| Original hub allocations, all retained in trace | 82,652 |
| Served execution requirements | 78,522 |
| Original allocations explicitly served by Manila | 12,981 |
| Reused legacy fallback Product/Hub classifications | 456 |
| Conserved demand quantity | 316,239.8449677472 |
| Precision-sensitive allocations (retained and supported) | 4 |
| Precision-blocked allocations after coordinated correction | 0 |

The earlier 456 assignment blockers are resolved under the clarified serving
scope; they are not missing policy rows. Consolidation at the documented serving
location also resolves fourteen of the eighteen earlier split-precision cases
without rounding, deleting or changing source demand. Four regionally served tiny
requirements are now supported by the explicit `ALL_POSITIVE_V1` isolated mode.
Both capstone scenarios preserve positive inventory, shortages, FIFO releases and
deliveries; KPI event inputs retain every positive quantity. Legacy engines keep
their existing 1e-9 defaults. Quantity denominators, event/order grains, lead-time
definitions, OTIF time deadlines and seven-KPI formulas remain unchanged.

The existing assumption register still lists `Supplier_to_Satellite_Lead_Time_Days`
as blank, `UNQUANTIFIED_SUPPORTING_ONLY`, unapplied. This is the specific inbound
timing gap for full-data service evaluation. The known supplier-to-Manila total
cannot automatically be assigned to regional hubs. Complete supplier plans and
opening/proxy coverage must also be supplied consistently with the documented
policies; service endpoints report exact validation failures for unsupported inputs.

## Efficiency and safeguards

Supplier-plan/coverage validation now indexes by requirement and product/location
rather than repeatedly scanning the entire forecast plan. Outstanding supplier
orders are indexed by receiving state. This changes lookup cost, not quantities,
order identity, chronology or legacy simulation behavior.

No production forecast or simulation pipeline was run. Production datasets,
archived outputs, weekly forecasts, allocation shares, frontend, existing runner,
legacy engine behavior and KPI definitions remain unchanged. New detailed local preparation
records are kept outside Git. The pre-existing untracked audit directory is left
untouched. No commit or push is performed.

Validation: the requested capstone API plus complete simulation suite passed
271 tests. Tests cover
supplier-to-hub receipt without Manila depletion, traceable Manila service,
split-demand consolidation, specific timing blockers, absent freight versus strict
cost validation, no fabricated approvals, retained shortages, paired evaluation
and DSS routes. `git diff --check` is required before delivery.

## Current controlled execution contract (2026-10-21)

Configure `MEDTEK_CAPSTONE_API_TOKEN` on the backend. Both POST endpoints require
`X-Capstone-Token`; absent configuration returns 503, missing/invalid credentials
return 403. Use a trusted operator/backend proxy; do not embed this execution
credential in a public frontend bundle. GET readiness contains aggregate status
and no product-level precision rows or raw assumption values. Historical routes
and production runners retain their existing behavior.

All successful capstone responses include `Contract_Version=CAPSTONE_V1`.
Evaluation and comparison include `Scenarios[]`, each with `Scenario_ID`,
`Topology`, `Quantity_Accounting`, `Accounting_Status`, aggregate `Physical_Flow`,
`KPI_Results`, `Cost_Results`, `Evidence_Blockers` and `Recommendation`. Existing
response keys are retained. Comparison also includes `Comparison_Checks`,
`Provisional_Service_Comparison` (descriptive aligned READY metrics only), and the
existing seven-criterion `Weighted_Evaluation`. Missing costs/capacity/scoring
rules produce null values, explicit blockers and NOT_READY, never a forced winner.
JSON serialization preserves sub-1e-15 positives without decimal-place rounding.

Optional input tables reuse the existing costing layers: `route_master`,
`operating_cost_reference`, `assumption_register`, `inbound_cost_reference`,
`two_go_rates`, `two_go_land_map`, `two_go_port_cluster_map`, `shipping_weights`.
Direct supplier shipment costing additionally accepts `inbound_shipments`,
`inbound_manifest_lines`, `inbound_costing_rules`, using the existing strict
supplier contract, unique manifests and dedicated quotes. The supported inbound
calculation remains approved PHP flat charges per explicit shipment, including
reviewed duty/brokerage/receiving/tax boundaries. No supplier shipment counts are
inferred from weekly orders. Other rate bases or FX need explicit supported rules.
Customer-delivery estimates retain all shipment-proxy/provenance blockers.
Facility/payroll use the selected receiving network, and provisional holding
calculations use known inventory value only, visibly separate from strict holding.

Optional `input_reuse` contains one row with explicit booleans
`Reuse_Policy_Opening_Balances`, `Reuse_Documented_Manila_Lead_Time`.
Opening reuse requires omitting `opening_inventory`: ready documented served-state
balances are copied from `serving_policy`, labelled `INITIAL_BALANCES_POLICY_PROXY`.
It does not overwrite explicit openings or invent opening coverage. Manila timing
reuse requires blank lane times and an applied CLIENT_PROVIDED assumption in DAYS
for `Central_Replenishment_Lead_Time_Days`. It retains the documented importation
total boundary without claiming separate processing/customs times. This reference
never fills regional timing. Supply opening coverage and supplier orders explicitly.

Optional `resource_summary` requires Scenario, Resource_ID, Hub_ID, Busy_Time,
Available_Time (HOURS), Window_Start_Day=0, Window_End_Day=the fixed horizon,
Demand_Workload_SHA256 (all-positive workload), Evidence_Source, Approval_Status,
Approval_Reference and Approved_By. Resource identities must be unique; all modeled
receiving hubs must be covered; capacities must be positive and busy time finite,
nonnegative and no larger than available time. Only approved, workload-bound
records enter the unchanged capacity-time KPI. No resource data exists in the
current frozen input set, so current resource utilization remains NOT_READY.

Full-data execution still requires quantified regional supplier timing, explicit
supplier origins/eligibility/order plans/coverage and complete financial/resource
evidence. Controlled fixtures can exercise the entire pair now. No production
simulation is registered, run or persisted by these endpoints. Local
`backend/audit_evidence/` is ignored by Git.
