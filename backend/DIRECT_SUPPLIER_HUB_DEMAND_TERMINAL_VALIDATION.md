# Phase 2E-A: demand coverage, precision, and terminal accounting

Status: **INACTIVE / NOT_READY**. Technical validation only. Direct supplier-to-hub
operations still require explicit client/adviser approval; earlier client guidance
supported Manila-first replenishment. No production engine or runner is activated.

## Exact current-input findings

Evidence is in `audit_evidence/phase_2ea/`. `summary.json` records SHA256 hashes of
all four input files. The new evidence files are analysis artifacts, not forecasts,
operational simulation outputs, revised mappings, or approved scenario inputs.

All 71,326 eligible Product x Region x Week records are traced without materiality
filtering. They contain 316239.8449677472 units (binary-float `math.fsum`). All are
conserved individually and in aggregate by the 82,652 allocated requirements.
Zero eligible source quantities, if supplied later, remain in source reconciliation
with zero allocations; positive quantities are never silently filtered.

| Region | Hub | Allocations |
| --- | --- | ---: |
| CENTRAL LUZON | MANILA | 10,590 |
| NCR | MANILA | 13,935 |
| NORTH LUZON | MANILA | 10,016 |
| SOUTH LUZON | MANILA | 10,798 |
| NORTH VISAYAS | CEBU | 4,837 |
| SOUTH VISAYAS | CEBU | 9,824 |
| MINDANAO | CDO | 11,326 |
| MINDANAO | DAVAO | 11,326 |

There are 11,326 Mindanao source records. Each produces two requirements; all
other source records produce one. Thus 71,326 + 11,326 = 82,652. Existing Mindanao
shares are 0.5143567783603802 (CDO) and 0.4856432216396198 (DAVAO). Shares are neither
rounded nor normalized by the new analysis.

## Precision findings and safe technical changes

`precision_allocations.csv` lists all 18 affected allocations, with original source
quantity strings, source week/region/product, hub/share, allocated value, and exact
binary `float.hex` representation. They arise from nine Mindanao source records:

| Product | Week |
| --- | --- |
| 803-MIN-VXC-012 | 2026-03-15 |
| 703-CHE-MC1-001 | 2026-03-22 |
| 701-MDX-HE3-001 | 2026-05-31 |
| 703-MIN-VS3-001 | 2026-06-07 |
| 703-MIN-VS3-002 | 2026-06-07 |
| 801-MDX-HPL-002 | 2026-07-12 |
| 803-MIN-VXI-013 | 2026-08-09 |
| 801-DGN-COA-010 | 2026-09-06 |
| 803-IDE-CAT-015 | 2026-11-15 |

Original quantities range from 1.2265545778798507e-9 to 1.68801165406629e-9,
each above `QTY_EPS=1e-9`. Multiplication by each existing share puts BOTH resulting
allocations below that threshold. Total affected quantity is
1.3162784466340895e-8. This is a threshold-crossing issue, not multiplication
underflow, a missing share, or permission to discard low demand. The audit does
not infer why a forecasting model produced those original positive values.

Safe changes implemented:

- Reuse the exact existing source multiplication and deterministic requirement
  identities. Cache region allocation tuples without changing ordering or shares.
- Reject actual floating-point underflow of a positive allocation.
- Reconcile each source row with relative tolerance 1e-12 and **zero absolute
  tolerance**, so an entire tiny quantity cannot be accepted as missing/zero.
- Preserve exact affected values in evidence and retain
  `DEMAND_PRECISION_UNSUPPORTED` in the customer workflow.

Do NOT simply remove that blocker or lower the global legacy tolerance. Existing
customer routines suppress tiny deliveries and FIFO recovery, treat tiny shortages
as filled, and clamp inventory. The KPI in-full predicate also has its existing
1e-9 allowance. An unchanged formula does not guarantee sound tiny-fragment
accounting if its event ledger is incomplete.

Future precision implementation should retain source units/quantities and use
strict-positive event scheduling plus magnitude/ULP-aware reconciliation in an
isolated kernel, across supplier balances, stock consumption, backorders, delivery
fragments and final checks together. It must not round units, aggregate away order
identities, move weeks, rescale KPI event quantities, or renormalize shares. Prove
compatibility on fully stocked and zero-stock tiny orders, tiny recovery fragments,
and mixed large/tiny balances first. Block numerically unrepresentable operations
rather than silently losing them. If acceptance requires changing the in-full
methodology, obtain adviser approval separately; this phase changes no KPI formula.

## All 456 uncovered Product/Hub combinations

`uncovered_product_hubs.csv` enumerates every combination and its affected row
count, quantity, policy classification, original satellite eligibility reason,
subcategory, active-month count, cutoff and evidence source.

| Hub | Product/Hub pairs | Affected allocations |
| --- | ---: | ---: |
| CDO | 161 | 4,130 |
| CEBU | 134 | 4,721 |
| DAVAO | 161 | 4,130 |
| Total | 456 | 12,981 |

All 456 have existing policy rows. Every row is explicitly
`MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE`, with required/ready flags false.
There are **zero missing policy rows** among these combinations. They cover 211
distinct products. Reasons from `SIM_SATELLITE_PRODUCT_POLICY.csv` are:

- 295 Product/Hub pairs (141 products): `CONSUMABLE_NOT_FAST_MOVING_BY_PROXY`.
- 161 Product/Hub pairs (70 products): `NOT_CONSUMABLE`.

The existing eligibility builder uses consumable classification and at least nine
active 2025 sales months as a fast-moving proxy, subject to configured overrides.
This is evidence about the existing model, not a newly approved direct-import
stock list. A legacy Manila fallback is not approval to reroute this new topology.

The coverage validator distinguishes missing rows, legacy fallback, required-ready
legacy policy, explicit direct assignment approvals, explicit Manila-served
approvals, and unsupported/unapproved assignments. An assignment approval still
requires Phase 2A lane validation and an approved operating policy. It cannot
create direct eligibility or turn coverage status READY. `MANILA_SERVED` at a
regional assigned hub is blocked; no mapping or demand is changed. Manila-serving
approvals can only describe requirements already assigned to Manila. Obtain an
approved scenario serving-policy design for any alternative routing of the 456
pairs, without changing the source weekly demand or existing allocation shares.

## Terminal-state compatibility

| Topic | Existing behavior | Phase 2E-A treatment |
| --- | --- | --- |
| Unfulfilled orders | Legacy may retain unmet demand; current direct workflow requires complete planned supply and eventual full delivery | Keep engines unchanged; independent validator accepts reconciled incomplete orders. Pair validator no longer automatically declares unfinished-order treatment aligned. |
| Backorders | Original order identities retained with FIFO; recovery may be partial | Require demand = released + backordered by customer allocation and reconcile balances by Product/Hub. |
| Outstanding replenishment | Direct full drain normally clears explicit orders; cutoff states may retain supply | Ordered = received + outstanding; reconcile supplier pipeline by destination separately from transfer commitments. |
| Customer in transit | Stock is deducted on release, before completion | Released = delivered + customer in transit. Completed-delivery rows alone cannot reconstruct a cutoff ledger. |
| Post-horizon deliveries | Both engines drain scheduled events; completions can occur after last week + 7 days | Partition before/at/after horizon without truncating existing KPI inputs. |
| Inventory at end | Clocks stop at reporting horizon while events can continue afterward | Require explicit observation day and boundary; distinguish horizon stock from drained-end stock. |
| Lead time | Mean for fully delivered logical orders only | Preserve helper; report completion counts, not zero lead time for unfinished orders. |
| OTIF | All logical orders remain in denominator | Preserve helper and original deadlines. |

New terminal contracts require explicit customer, inventory and supplier ledgers;
no missing quantities default to zero. Stock conservation includes inbound/outbound
transfers and an explicit transfer-in-transit balance. Final supplier and transfer
on-order quantities are separate. Customer/supplier references must name actual
inventory states; global totals cannot hide a wrong receiving hub. Same-scope
comparison requires reconciled ledgers, the same canonical logical workload,
reporting horizon, observation day and inclusive/exclusive boundary. Outcomes
(backorders, remaining stock, transit) need not be equal across networks.

These validators inspect caller-supplied normalized evidence; they do not prove
its source completeness, policy approval or timestamp authenticity. Snapshot
adapters from BOTH actual engines remain necessary. Adapters must preserve split
order identity, include explicit undelivered releases and transfer commitments,
reconcile opening commitments, and block unsupported anonymous pipelines. No
production adapter or new incomplete-supply execution policy is implemented here.

The existing methodology checker now blocks alignment if either result contains
unfinished logical orders, because the current direct execution path is still
complete-supply-only. This is a compatibility blocker, not a requirement to force
fulfillment. A future approved incomplete-supply path and terminal adapters must
replace this narrow guard with actual equivalent-scope reconciliation.

## Reproduction and validation

From repository root, with backend dependencies available:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python -m analytics.simulation.demand_coverage_audit --inputs backend/data/outputs/simulation_inputs --evidence-dir /tmp/medtek-new-coverage-evidence
DATABASE_URL=sqlite:// PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python -m unittest discover -s backend/analytics/simulation/tests -t backend -q
```

The evidence directory must be new. The writer rejects the backend production
data tree and descendants of the supplied input directory; it never overwrites
an existing evidence directory. Production inputs are only read. Evidence analysis
runs no simulation. Unit tests use synthetic fixtures, temporary files or mocks.
A temporary environment outside the repository was used because the available
Python environment lacked FastAPI; no repository dependency files were changed.

## Verification results

- Full simulation suite: **214 tests passed**, including **25 new Phase 2E-A tests**.
- Final-source coverage analysis reproduced all four checked-in evidence files
  byte-for-byte in a new temporary directory. All four production input hashes
  remained unchanged.
- `git diff --check` passed. Only the listed source, tests, documentation and new
  audit-evidence files changed; no production data/results or frontend changed.
- FastAPI/Starlette emitted a test-client deprecation warning; no test failed.
- No production forecast or operational simulation was executed. No commit/push.

## Remaining decisions and activation gates

1. Client/adviser approval of direct topology and exact supplier/product/hub lanes.
2. Explicit serving/stocking decisions for the 456 pairs; no inferred regional stock
   and no automatic new-scenario Manila fallback.
3. Validated tiny-quantity execution across all accounting layers; separate approval
   if KPI methodology or indivisible-order assumptions must change.
4. Approved terminal policy: event drain versus fixed observation cutoff, boundary,
   post-horizon delivery/cost reporting, outstanding orders and opening commitments.
5. Approved opening balances and supplier plans, including treatment of supply
   shortfalls. Existing direct complete-coverage contract stays in force for now.
6. Actual-engine snapshot adapters and comparison tests, then complete inbound,
   customer, holding/facility/payroll costing and resource evidence.
7. Controlled gated integration, persistence/versioning, frontend synchronization,
   scoring normalization, and final decision-support validation in later phases.

Forecasts, shares, production datasets/results, legacy engines, KPI formulas,
3PL provenance, inbound costing, production runners and frontend remain unchanged.
Strict TLC, Resource Utilization and final recommendations remain **NOT_READY**.
