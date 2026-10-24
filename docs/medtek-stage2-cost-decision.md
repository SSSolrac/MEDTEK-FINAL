# Stage 2: cached conditional TLC and decision evidence

Stage 2 works in the existing isolated closure worktree. It does not execute
SimPy, change routing, reimplement the release ledger, or write production runs.
All client traces, financial references, request sheets and outputs remain outside
Git under `~/Downloads/MedTek_TLC_Decision_Evidence/`.

The cache remains the exploratory, unapproved, cold-start pair. Both accounting
ledgers reconcile and all 34 paired checks pass for 71,326 eligible demand rows
and 316,239.8449677472 units. Supplier origins, transport-mode assignments and
regional lead times remain hypothetical and unapproved. Conditional prospective
cost acceptance cannot establish observed operating readiness.

## Implementation and verification

- `backend/services/capstone_cost_evidence.py` validates the paired JSON and
  exact cached cost-event catalogue. It integrates quantity-days from frozen
  openings and logged physical before/after transitions over [0,364). Because
  the cache is sorted for display, same-day transitions are reconstructed as
  exact connected chains. All movements must reconcile independently, positive
  quantities remain in the independent flow ledger, terminal stocks must agree,
  and the independently summed areas must match the recorded snapshot. A separate
  compensated flow integral includes every signed movement times its remaining
  reporting-period duration, including tiny quantities below stock-float resolution.
  Delivery
  completion is not another stock decrement. Post-horizon physical movements
  reconcile without adding holding duration to the fixed reporting period.
- The same module validates supplied PROSPECTIVE_COST_V1 shipment lines against
  every event identity, component, physical leg, origin/destination, timing and
  exact compensated quantity sum. Distinct transport legs require distinct
  actual events. V1 consolidation also requires matching release/order and completion
  times; cross-time weekly consolidation requires a separately supported extension.
  Split completions and event-to-multiple-shipment splits remain
  explicit. Missing, duplicated or overallocated quantities withhold all
  conditional totals even if an acceptance fingerprint is re-bound.
- Resource evidence uses `validated_resources`: source-supported busy/available
  HOURS for every applicable hub, 364-day windows, workload hash and real approval.
  Resource IDs repeated across hubs need an explicit distinct-local-resource basis
  and allocation reference. A repeated shared pool is blocked. Ambiguous shared
  resource hours cannot fund an accepted hourly-payroll total either. Throughput
  never becomes a guessed busy-time or capacity denominator.
- Complete supplied evidence goes through `costs_for_scenario`,
  `calculate_conditional_cost`, `comparison_decision` and `decision_evidence`.
  Strict operational TLC and the operating recommendation stay NOT_READY. Full
  C and D prospective totals and D−C are returned together only when the existing
  full paired cost gate passes; a service-only result never selects a network.
- `backend/services/capstone_decision.py` adds `FACILITY_COST` to the existing
  fingerprint-bound sensitivity dimensions and affine complete-cost equation
  validator. This supports accepted facility break-even equations, not guessed
  ranges or an operating recommendation. Supplier lead-time response remains
  blocked without supported paired-response evidence.
- `backend/tools/medtek_tlc_decision.py` checks raw source and cache fingerprints,
  reconstructs the exact applied in-memory scenario classification, and exports
  coverage and acceptance requests. Additional CSV inputs may supply only cost,
  resource, normalization, acceptance or sensitivity tables. They cannot replace
  frozen demand or routing. Blank request sheets and owner edits are preserved.
  Legacy diagnostic subtotals are excluded from the financial JSON so a missing
  expense cannot appear as a complete zero-cost component.
- `backend/analytics/simulation/tests/test_capstone_cost_evidence.py` covers
  conservation, fixed boundaries, same-day display order, multi-leg flows,
  partial/split events, positive tiny inventory, lost movements, missing versus
  explicitly supported zero expense, shared-resource double counting, stale
  cache/acceptance, complete synthetic READY and incomplete NOT_READY paths.
  Its synthetic approvals are labelled TEST_ONLY and never become client input.
- `backend/tests/test_capstone_api.py` now checks the seven required sensitivity
  dimensions, including facility cost, rather than the old six-dimension count.

## Observed numerical diagnostics

The stock logs contain 31 Decentralized positive movements totalling
1.6985368732173878e-14 simulation units whose before/after stock floats are
identical. The quantities and customer release links are retained. They do not
represent missing customer orders or deliveries.

An experimental check requiring every positive movement to change the stock
float was too strict for the cost contract. It was replaced by an independent
flow integral: opening stock × 364 plus every signed movement × remaining
in-period duration, with compensated sums. The flow integral, stock-transition
integral and recorded snapshot reconcile for all 616 Centralized and 1,074
Decentralized states using the existing contract's tolerances. Per-state signed
net movements, closing-ledger residuals and bounded representation budgets remain
visible. The 31 events stay in `*_private_resolution_limits.csv` as diagnostics.
No event quantity was erased, no tolerance increased, and no physical simulation
was modified or rerun. Material flow, stock, horizon or area mismatches still
block conditional cost and preference, even with complete financial acceptance.

Earlier local logs with the experimental stricter check are historical
investigation output. Current results are `cost_exposure_checks.json` and the
latest `stage2_final_verified.log` in the local evidence directories.

## Rates, normalization and acceptance

PROSPECTIVE_COST_V1 requires the original nine scenario-keyed tables. The exported
headers come directly from that implementation. No acceptance status, signer,
reference, physical origin, provider, shipment count, KG/CBM or rate is invented.
One completed event per diagnostic lot is a transparent candidate rule only;
billable shipment count stays unknown until a genuinely reviewed consolidation
rule and exact manifest are supplied.

The existing V1 tariff executes an inclusive PER_SHIPMENT, PER_KG or PER_CBM
rate. The supplied 2GO cards have threshold/excess bands, minimum CBM, fees,
valuation and VAT/stamp structures. `tariff_model_compatibility.csv` records why
these cannot be silently flattened into accepted V1 rates. Historical inbound
medians remain comparison references, with no automatic 2026 regional relevance.
FREIGHT/DUTIES/BROKERAGE/RECEIVING/TAX and product-landed-value overlap require
explicit source-supported boundaries.

`scoring_rule_proposal.json` uses the existing scorer schema, with PROPOSED status
only. It proposes fixed natural 0–100 domains for percentage criteria and leaves
cost/lead-time upper references and utilization target bounds blank for owner/
adviser review. No bounds come from the two candidates. All seven weights remain
30/20/15/15/10/5/5. Stockout occurrence uses the established logical-order stockout
rate for scoring; its count remains separate. Resource utilization uses an
accepted fixed target range, never "maximum is best." Exact equal scores tie;
missing/invalid inputs block the whole score without reweighting. Existing
manuscript benchmarks remain separate proposed benchmarks, not accepted scales.

No real nine-table complete accepted costing, resource schedules, normalization
approval, paired assumption acceptance or sensitivity ranges have been supplied.
All monetary totals, deltas, scores, break-even points and preferred network
remain withheld in this run. Inventory purchase value and partial investment
proxies are not logistics expenses.

## Local reproduction

From the closure worktree with the `medtek-dss` Python environment:

```sh
python backend/tools/medtek_tlc_decision.py \
  --cache "$HOME/Downloads/MedTek_Local_Closure_Evidence/paired_2026_base" \
  --output "$HOME/Downloads/MedTek_TLC_Decision_Evidence"
```

For a subsequent check add `--cache-lock /path/to/cache_manifest.json`.
Use `--inputs /path/to/supplied_tables` for genuine CSV inputs; header-only
CSV templates do not supply evidence. Only explicitly supplied `TRUE`/`FALSE`
in the decision acceptance's incomplete-order lead-time field are parsed as
booleans. Nothing else fills or promotes acceptance. Complete metadata first,
review the resulting `acceptance_bindings.json`, and have the actual owner bind
acceptance to the final unchanged content. Editing any bound input requires
review of its new fingerprint.

Required deliverables include READINESS_MATRIX.md, component_evidence.csv,
event_shipment_manifest_summary.csv, inventory_quantity_days_summary.csv,
rate_coverage.csv, hub_operating_cost_coverage.csv, resource_coverage.csv,
tlc_comparison.json, decision_comparison.json, MISSING_INPUTS_FOR_ACCEPTANCE.md,
REPRODUCE.md and cache_manifest.json. Private per-product exposures and event
lots accompany them. Source-reference copies and blank input templates stay
separate. No client records or generated financial outputs are tracked in Git.

The shortest remaining financial action is to return the owner-reviewed
`valuation_acceptance_request.csv` and annual carrying-rate boundary. This
supports holding arithmetic without first resolving freight quotations. The
complete TLC validator still withholds totals until every other component and
genuine input-bound acceptance also passes.

## Validation

- Simulation and capstone API regression suite: 380 passed, 285 subtests.
- Focused costing/decision suites: 82 passed, 30 subtests.
- Frontend production build: passed.
- Broader backend attempt: 435 passed, 16 failed, 53 errors, 304 subtests. The
  remaining failures/errors require absent historical Sales workbooks, forecast
  output, assumption-register fixtures or the production-copy database. No
  production database or client dataset was invented to make those tests pass.
- Cached trace/source hashes and the original simulation-code diff still match
  the successfully paired Stage 1 run. No client output is tracked. No commit,
  push or merge was performed.

The local `VERIFICATION.json` and test logs under
`~/Downloads/MedTek_Local_Closure_Evidence/stage2_*.log` retain exact evidence.

## Review locations

- `backend/services/capstone_cost_evidence.py`: 32, 72, 129, 217, 265
- `backend/tools/medtek_tlc_decision.py`: 28, 46, 62, 203
- `backend/services/capstone_decision.py`: 12, 92
- `backend/analytics/simulation/tests/test_capstone_cost_evidence.py`: 183, 198, 365, 379
- `backend/tests/test_capstone_api.py`: 62
