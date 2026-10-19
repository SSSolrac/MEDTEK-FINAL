# Phase 2E-B: coordinated precision safeguards and isolated comparability

**INACTIVE / NOT_READY for production. No scenario winner is produced.**
The direct-import topology remains proposed, subject to client/adviser approval;
earlier client guidance supported Manila-first replenishment. This phase adds
supplier precision corrections, fail-closed customer guards, actual-engine
terminal adapters and stronger isolated pair validation. It does not enable
end-to-end tiny customer orders or incomplete-supply direct execution.

## A. Precision trace and corrections

| Accounting stage | Finding | Phase 2E-B behavior |
| --- | --- | --- |
| Forecast requirements | Existing exact source multiplication produces the eighteen small positive allocations; Phase 2E-A already blocks underflow and reconciles each source | Preserve forecast quantities, shares, dates and requirement identities |
| Supplier orders / coverage | Isolated `_equal()` had an absolute 1e-9 allowance, allowing an entire tiny missing quantity to compare equal to zero | Relative 1e-12 reconciliation with zero absolute allowance, finite values required; no legacy tolerance change |
| Supplier on-order / receipts | Receipt subtraction then clamping could erase another tiny outstanding order | Track outstanding order IDs; recompute remaining destination commitments from those identities, without dust clamping |
| Inventory additions | A tiny receipt can disappear when added to a much larger float balance | Check represented movement against the actual balance delta; block unrepresentable movements or negative balances |
| Demand / immediate fulfillment | Shared customer routine can treat a tiny shortage as fulfilled and clamp tiny positive remaining stock | Isolated preflight guard blocks positive tiny stock, requests and remainders before inherited mutation |
| FIFO backorders / recovery | Shared routine skips tiny stock/queue fragments and clamps balances | Isolated guard blocks affected recovery/fragments; no anonymous or fabricated customer release |
| Delivery | Client-range routine suppresses quantities <=1e-9; fixed-route override previously differed | Both isolated delivery methods explicitly block tiny fragments until coordinated semantics are validated |
| Availability | Shared clock counts stock >1e-9 as available, while integrating positive on-hand quantity | Preserve definition; this remains a blocker for claiming exact tiny-stock availability |
| Terminal accounting | Absolute allowance can hide complete tiny quantity loss | Keep the Phase 2E-A relative-only reconciler; actual adapters reconcile physical engine snapshots and movement ledgers |
| KPI inputs / completion | Shared logical in-full predicate allows requested minus 1e-9 | Preserve formula and demonstrate its limitation with a regression fixture; do not label tiny partial delivery exact fulfillment |

Concrete unchanged legacy reference points: `engine.py` demand filter 441;
availability 1554; delivery suppression 1714; shortage forgiveness and stock
clamp 2065-2078; recovery suppression/clamping 3129-3227. `kpi.py` immediate
fulfillment tolerances 269-282 and logical in-full allowance 817 remain unchanged.
The supplier-side correction belongs to `direct_supplier_hub_engine.py` only.
Its stricter equality is consumed by isolated direct components/methodology, not
by the legacy production engine.

`_checked_balance_change()` does not rescale units, forgive negative stock, or
make arbitrary rounding adjustments. It preserves representable movements and
explicitly blocks mixed magnitudes that cannot retain a movement accurately.
SimPy process exceptions now retain their structured blocker report when SimPy
reconstructs the exception; previously a runtime blocker could become an
AttributeError because exception arguments contained only its message.

### Actual eighteen numerical patterns

The new synthetic tests copy all nine original quantity values and the two
unchanged shares (0.5143567783603802 and 0.4856432216396198). Product labels in the
test document provenance; execution uses only the existing synthetic P1 product,
explicit test lanes, approvals and balances. No historical file is edited/read
by these unit fixtures.

All eighteen supplier receipts preserve their positive allocated quantity at
zero-opening synthetic regional destinations. A separate receipt test confirms
that one tiny receipt does not erase the next outstanding tiny order. Customer
execution remains blocked for every original pattern.

**Why not remove the final customer blocker:** changing scheduling alone is not a
coordinated correction. A requested quantity of 1.5e-9 and a delivery of .75e-9
still meet the unchanged KPI in-full allowance. Shared availability also uses a
materiality threshold. Validating positive event arithmetic alone cannot approve
a different KPI interpretation. Retain `DEMAND_PRECISION_UNSUPPORTED` and runtime
`CUSTOMER_PRECISION_COORDINATION_REQUIRED` until an approved isolated customer,
recovery, availability and KPI-input design is implemented and tested together.
Do not globally lower QTY_EPS or round source demand.

## B. Actual-engine terminal adapters

`capture_opening(owner)` reads real initialized engine balances and RNG state
before scheduling. It rejects nonzero anonymous opening pipelines/backorders,
already-scheduled engines and missing state scope. It does not choose opening
stocks from a new policy.

`adapt_terminal(owner, capture, observed_day=..., boundary=...)` reads executed
chronological `logger.rows`. The existing `to_frame()` sorts same-time rows by
event type for presentation, which is unsuitable for reconstructing receipt /
demand / FIFO priority. No logger or engine scheduling method is changed.

Supported evidence:

- Canonical Product/Region/Week logical identity, distinct from physical hub
  allocations and original scenario-specific order-number formats.
- One original logical identity across split hubs; duplicate/reused identities
  or multiple immediate fulfillment records are blocked.
- Immediate customer releases and actual FIFO recovery; undelivered releases
  remain customer in-transit quantities, with no fabricated completion.
- Actual supplier order/receipt pairs and outstanding quantities. Legacy log IDs
  are evidence identifiers, not invented external shipment IDs. Ambiguous or
  missing receipt linkage is blocked.
- Monthly transfer commitments, dispatched quantities, received quantities,
  physical transfer transit, and waiting-dispatch backlog separately.
- Remaining physical inventory and customer backorders from actual logged
  snapshots, reconciled to movements; complete observed prefixes also check live
  inventory and waiting-transfer balances.
- Declared inclusive/exclusive boundary, reporting horizon and observation day;
  recorded completions partitioned before / at / after the reporting horizon.
- Frozen source workload conservation within the observed demand-arrival scope.

Adapters inspect completed isolated evaluations or already-executed live prefixes.
They never advance SimPy, reschedule work, force delivery, create stock, truncate
KPI inputs or write simulation results. Incomplete legacy demand and outstanding
supplier/transfer quantities are valid reconciled accounting outcomes.

Limitations remain explicit: raw chronological logs and an opening capture are
required. Historical sorted CSVs alone cannot establish same-day chronology or
complete opening commitments. Anonymous recovery, unsupported opening pipelines,
unobserved future boundaries, missing transfer-request evidence, and ambiguous
supplier receipts block normalization. Existing direct execution still requires
complete planned supply and eventual fulfillment; its cutoff evidence can contain
backorders/transit, but this does not approve a new incomplete-supply policy.

## C. Paired comparison contracts

`validate_engine_pair()` composes the existing methodology checks with actual
terminal adapters and bindings between engine results and live evidence. Callers
must supply explicit synthetic/approved comparison evidence; no fixture approval
is usable as MedTek approval.

Existing checks remain: identical frozen workload/horizon; client-range delivery
method and upper-bound deadlines; matching immediate partial policy; FIFO retained
backorders; receipt-before-demand event priority; logical-order denominator;
actual timestamps and delivery accounting; approved topology-specific state sets.

Additional required evidence fields are:

- `Central_Inputs_SHA256`, `Direct_Inputs_SHA256`: fingerprints of captured
  workload, openings/state identities, initial RNG state and explicit supplier
  plan (destination/quantity/order timing/lead/lane references where available).
- `Opening_Methodology=EXPLICIT_TOPOLOGY_SPECIFIC_OPENINGS`.
- `Supply_Opportunity_Policy=TOPOLOGY_SPECIFIC_EXPLICIT_PLANS`.
- `Reporting_Boundary_Approval_Reference`, explicit `Observation_Day` and
  `Observation_Boundary` matching the actual validation request.
- `Terminal_Scope_Policy=EVENT_DRAIN_WITH_DECLARED_OBSERVATION`.
- All existing comparison approval/status/reference fields.

Different opening quantities, state counts and supplier opportunities are not
normalized into equality. The actual input fingerprints let client/adviser review
those differences explicitly. Structural binding does not authenticate a signature
or itself prove that the selected policies form a fair study comparison. It also
does not approve freight/cost evidence absent from these fingerprints.

Actual direct events and inventory summaries must match their engine. Both
terminal ledgers must reconcile the same canonical logical workload, horizon,
observation and boundary. Remaining stock/backorders/transit need not be equal
across networks. Current full-drain completion-scope restrictions remain in force.

### Random streams

The stronger checker requires different captured initial generator states for the
existing `INDEPENDENT_STREAMS_SAME_DISTRIBUTION` policy. Identical seeds do not
satisfy that gate. Each scenario is reproducible with its declared stream; the
client-range distributions/deadlines match. Tests demonstrate that even equal
seeds can give different delivery sequences because event release order and
fragmentation differ. Different initial states do not certify statistical
independence or establish paired identical draws. Replication design and approved
stream policy remain client/adviser methodological decisions.

Small paired fixtures use one frozen workload. One fixture has three logical
orders and five physical allocations after Mindanao splitting, with conserved
quantity and deduplicated stockouts. Results are isolated methodology evidence,
not production approval, approved costs or a model winner.

## D. Seven KPI definitions

| KPI | Definition preserved | Readiness limitation |
| --- | --- | --- |
| Total Logistics Cost | Required logistics components with existing provenance/completeness gates | NOT_READY without complete approved supplier, customer, holding/facility/payroll evidence |
| OTIF / Delivery Service Level | All logical demand orders; in-full and on-time against original-demand deadline | Same existing client upper-bound proxy; tiny in-full allowance remains unchanged |
| Lead Time | Original demand to final delivery, for fully delivered logical orders | Conditional completion mean; unfinished orders do not become zero lead time |
| Product Availability | Available Product/Hub state-time divided by tracked state-time | Same horizon; topology-specific state counts need approval; >QTY_EPS materiality unchanged |
| Stockout Occurrence | Logical shortage events, recombining split allocations | Count stays distinct from the supporting/scored stockout event rate |
| Order Fulfillment Rate | Immediate quantity fulfillment divided by demand quantity | Later FIFO recovery does not revise initial fulfillment |
| Resource Utilization | Busy/available evidenced resource-capacity time | NOT_READY without capacities and activity evidence |

Terminal completion counts are physical-accounting diagnostics using relative-only
reconciliation; they do not replace the existing KPI in-full predicate or
published KPI denominators. This distinction matters for the blocked tiny cases.

All formulas remain in the unchanged `kpi.py`. Direct result cost summary and
readiness gates remain unchanged. No final recommendation can be approved by
this isolated alignment result; production status is always NOT_READY.

## E. Product/Hub blockers and full-workload boundary

Read-only coverage analysis reconfirmed 71,326 eligible source records, 82,652
allocations and 316239.8449677472 units, conserved individually and in aggregate.
All eighteen precision blockers remain visible. All 456 legacy-fallback
Product/Hub pairs, affecting 12,981 allocations, remain blocked for unsupported
new-topology assignment. The unchanged Phase 2E-A coverage validator distinguishes
approved assignment indices from validated lanes, Manila-served requirements,
legacy fallback and missing/unapproved assignments. No regional stock or Manila
redirection is inferred.

New detailed coverage evidence is outside Git at
`/tmp/medtek-phase2eb-evidence-unhmzsny/coverage/` (input hashes, all eighteen
allocations, all 456 pairs and regional summaries). The pre-existing untracked
`backend/audit_evidence/` directory was left untouched. No production simulation
was run; this coverage operation only reads source inputs and writes new external
audit artifacts. It is not a full-workload operational evaluation.

## F. Exact files

Modified:

- `analytics/simulation/direct_supplier_hub_engine.py`
- `analytics/simulation/direct_supplier_hub_fulfillment.py`

Added:

- `analytics/simulation/direct_supplier_hub_terminal.py`
- `analytics/simulation/direct_supplier_hub_comparison.py`
- `analytics/simulation/tests/test_direct_supplier_hub_comparability.py`
- `DIRECT_SUPPLIER_HUB_COMPARABILITY.md`

No legacy engine, KPI, forecast, production runner, frontend, cost/provenance
module, production dataset or archived simulation result is modified.

## G. Validation

Run from repository root with backend dependencies available:

```sh
DATABASE_URL=sqlite:// PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python -m unittest discover -s backend/analytics/simulation/tests -t backend -q
git diff --check
```

The temporary dependency environment from Phase 2E-A was reused; no dependency
files were edited. All engine runs in tests are small synthetic fixtures. No
production forecast, pipeline, importer or operational simulation is executed.

Verification: **239 simulation tests passed**, including **25 new Phase 2E-B
tests** (37.357 seconds for the final full-suite run). `git diff --check` passed.
The only test warning was the existing FastAPI/Starlette test-client deprecation.
Read-only full-input coverage revalidation conserved every source record and
confirmed all eighteen precision and 456 policy blockers, with input hashes in
the new external evidence bundle. Legacy regression/provenance/readiness tests
remain passing.

## H-I. Decisions and remaining controlled-integration work

1. Approve direct supplier/product/hub eligibility and the proposed topology.
2. Resolve the 456 serving-policy assignments without changing historical demand
   or existing regional allocation shares; approve any separate routing contract.
3. Approve the tiny-quantity interpretation if changing shared availability or
   in-full methodology is necessary; implement coordinated isolated customer,
   recovery and KPI-input handling before lifting the explicit precision gates.
4. Approve actual topology-specific openings, supply opportunities and timing,
   terminal observation boundaries, post-horizon reporting and random replication
   design. Fingerprints must bind the reviewed inputs.
5. Specify shortage policy and explicit opening commitments before relaxing the
   direct complete-supply restriction. No incomplete-supply activation is added.
6. Validate complete inbound/customer/holding/facility/payroll costs and resource
   capacities; retain Phase 1 provenance and direct-inbound separation safeguards.
7. Only afterward consider gated production routing, versioned persistence,
   controlled end-to-end validation, frontend synchronization and approved scoring
   normalization. Strict TLC, Resource Utilization and final recommendation stay
   NOT_READY wherever evidence is absent.

No commit or push is performed.
