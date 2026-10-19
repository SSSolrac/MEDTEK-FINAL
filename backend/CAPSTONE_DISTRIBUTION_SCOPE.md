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
that is its source. The readiness API exposes its assumption-register reference;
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
| Remaining sub-tolerance execution requirements | 4 |

The earlier 456 assignment blockers are resolved under the clarified serving
scope; they are not missing policy rows. Consolidation at the documented serving
location also resolves fourteen of the eighteen earlier split-precision cases
without rounding, deleting or changing source demand. Four regionally served tiny
requirements remain explicit numerical blockers. Neither the global tolerance nor
KPI semantics is silently changed to make them pass.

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
legacy engine and KPI formulas remain unchanged. New detailed local preparation
records are kept outside Git. The pre-existing untracked audit directory is left
untouched. No commit or push is performed.

Validation: the complete simulation suite passed 251 tests, including 12 new
capstone tests. The existing simulation API suite passed 8 tests. Tests cover
supplier-to-hub receipt without Manila depletion, traceable Manila service,
split-demand consolidation, specific timing blockers, absent freight versus strict
cost validation, no fabricated approvals, retained shortages, paired evaluation
and DSS routes. `git diff --check` is required before delivery.

## Remaining work for the actual study comparison

1. Supply quantified supplier-to-regional-hub timing and lane/product evidence;
   reuse known supplier-to-Manila timing within its actual documented boundary.
2. Supply or derive traceable destination supplier plans and opening/proxy coverage
   from applicable documented policies, without inventing missing inputs.
3. Complete coordinated handling for the four remaining numerical cases while
   preserving stock, deliveries, backorders and the existing KPI definitions.
4. Complete supplier/customer/holding/facility/payroll cost evidence and actual
   capacity/activity evidence before TLC or utilization can be ready.
5. Run the full frozen-workload pair only after its specific executable-input
   blockers clear. Review comparison checks, completion counts and input budgets.
6. Persist/version controlled results and synchronize the frontend after a valid
   full comparison exists. Keep normalization and final recommendation gates until
   the required cost/service/resource evidence is complete.
