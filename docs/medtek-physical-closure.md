# MedTek physical-event closure

Work in the isolated `fix/medtek-physical-release-ledger` worktree based on remote
main `29dc57a`. The original `fix/capstone-numerical-precision` checkout and its
uncommitted files remain untouched. Its three implementation changes and three
synthetic tests were copied into this worktree; nothing was committed or pushed.

## Implementation rationale

- `backend/analytics/simulation/engine.py`: 1590, 1986, 2209, 3149
  `Customer_Release_Links_V1` field on `BACKORDER_FULFILLMENT` records the same
  customer quantities used to schedule physical deliveries. Aggregate event type
  and existing fields remain available. The producer computes remaining recovery
  from the whole release list with `math.fsum`. Live aggregate backorders are
  independently summed from pending FIFO records, with anonymous opening
  obligations tracked separately. A changed live aggregate fails with
  `BACKORDER_LEDGER_MISMATCH` before release; it is never normalized silently.
  Frozen demand uses the same round-trip float parser as the direct contract;
  a pandas string parser otherwise changed some represented input quantities.
  Supplier on-order quantities likewise use an independently summed placement/receipt
  ledger, eliminating terminal positive cancellation residuals while rejecting
  overreceipts, lost movements and live-ledger mismatches.
- `backend/analytics/simulation/direct_supplier_hub_fulfillment.py`: 183
  that opening-obligation ledger in the direct kernel's independent constructor.
  The direct supplier-to-hub topology and Manila fallback remain unchanged.
- `backend/analytics/simulation/direct_supplier_hub_terminal.py`: 81
  V1 links, validate customer identity, positive quantities, unique allocations,
  outstanding demand and independent aggregate reconciliation. Older logs retain
  their aggregate FIFO path. Release and delivery totals use whole order event
  lists with compensated sums. Overdelivery is rejected at each completion.
  Supplier receipt matching indexes exact IDs or product/hub candidates instead
  of scanning the entire supplier ledger, preserving ambiguous-match failures.
- `backend/analytics/simulation/direct_supplier_hub_engine.py`: 91
  user's bounded represented-movement fix; lost movements and negative physical
  balances still fail. No global quantity tolerance changed.
- `backend/analytics/simulation/tests/test_customer_release_ledger.py`: 22, 49, 64, 84, 104, 121, 143, 163
  regressions cover multiple releases, reverse completion order, split
  completions whose iterative sums falsely overdeliver, cumulative subtraction
  drift, independently summed pending balances, material corruption, unlinked
  recovery, negative backorders and live-state mismatch. The three supplied
  numerical test modules remain included.
- `src/pages/DecisionSupport.tsx`: 38
  recommendation readiness from the absence of accepted conditional findings in
  stored comparisons. No scoring algorithm or approval status changed.
- `backend/tools/medtek_closure_audit.py`: 63
  exact float round-trip private events, actual cost event catalogues, diagnostic
  event lots/manifests, positive inventory quantity-day exposures, required cost
  columns extracted from the contract, and component readiness. Outputs must be
  outside this repository. Diagnostic lots have no approval, provider, price,
  weight or billable-shipment assertion.
- `backend/tools/medtek_reference_readiness.py`: 13
  demand to the separately supplied references, preserving missing and unvalidated
  rows. Reference value-days are partial investment/exposure proxies, never TLC.

## Reproduction

Use the existing `medtek-dss` Python environment. From `backend`:

```sh
python -m pytest -q analytics/simulation/tests tests/test_capstone_api.py
```

Two existing tests require ignored local `SIM_COST_COMPARISON.csv` and
`SIM_KPI_COMPARISON.csv` under `backend/data/outputs/simulation_runs/`. Copy those
from the user's existing checkout for local testing; never commit them.

From the worktree root:

```sh
python backend/tools/medtek_closure_audit.py \
  --trial-runner "$MEDTEK_TRIAL_RUNNER" \
  --scenario-package "$MEDTEK_SCENARIO_PACKAGE" \
  --output "$HOME/Downloads/MedTek_Local_Closure_Evidence/paired_2026_base" \
  --variant base --exploratory-test
python backend/tools/medtek_reference_readiness.py \
  --audit-output "$HOME/Downloads/MedTek_Local_Closure_Evidence/paired_2026_base" \
  --references "$HOME/Downloads/MedTek_Cost_References.zip" \
  --scenario-package "$HOME/Downloads/MedTek_Scenario_Package.zip"
npm run build
```

The audit uses the kit's real `load_tables`, `preflight`, `run_trial` and summary
functions, including the same separate seeds 42/73. Original lane statuses remain
`PROPOSED_PENDING_ACCEPTANCE`; the kit changes classification only in memory for
this unapproved diagnostic. A forecast row or supplier-order line never becomes
an asserted billable shipment. Each completed event is one explicitly unaccepted
candidate lot; split completions retain distinct event identities. A supplied
and accepted consolidation/provider/package rule must replace this diagnostic
rule before costs can be accepted. All completions reconcile independently of
whether booking is inside the reporting period or completion is after day 364.

## Evidence and remaining gates

Local evidence directory: `~/Downloads/MedTek_Local_Closure_Evidence/`.
`paired_summary.json` and `paired_result.json` in the final audit directory are
usable only after the audit command succeeds, both accounting statuses reconcile,
and all comparison checks pass. Earlier `audited_base`, `final_base` and `reconciled_base` artifacts describe
blocked intermediate runs and cannot support KPI comparisons. The first blocked
run found aggregate/FIFO drift, motivating the independent pending ledger.

No nine-table prospective cost register, workload-bound resource capacity,
accepted common normalization, or input-bound decision/sensitivity acceptance was
supplied. Operational TLC and final recommendation remain `NOT_READY`; conditional
TLC, seven-KPI scores, delta and preferred network are withheld. Missing cost
components are never zero. The contract requires all seven components:
SUPPLIER_INBOUND, CUSTOMER_DELIVERY, STOCK_TRANSFER, INVENTORY_HOLDING,
FACILITY_WAREHOUSE, LOGISTICS_LABOUR and OTHER_LOGISTICS. Expense boundaries must
cover all applicable hubs over 364 days. Holding requires every positive
quantity-day state, supported PHP/UOM values, an accepted annual rate and explicit
nonoverlap with facility, labour and transport.

Next review must supply physical supplier origins, complete 2026 PHP tariffs and
charge boundaries, accepted KG/CBM/UOM physics, evidenced shipment consolidation,
all positive inventory valuations, holding-rate exclusions, complete scenario
expense allocations with common/incremental treatment, and resource busy and
available hours bound to the workload. Retain manuscript weights 30/20/15/15/10/5/5
and review a single fixed common normalization before scoring. Bind actual cost
and workload fingerprints to genuine acceptance and regional inbound/delivery,
holding, facility and supplier-lead-time sensitivity cases. An accepted conditional
preference must be labelled `CONDITIONAL_SCENARIO_PREFERENCE`.

## Review locations

- `backend/analytics/simulation/engine.py`: 1590, 1986, 2209, 3149
- `backend/analytics/simulation/direct_supplier_hub_terminal.py`: 81
- `backend/analytics/simulation/direct_supplier_hub_engine.py`: 91
- `backend/analytics/simulation/direct_supplier_hub_fulfillment.py`: 183
- `backend/analytics/simulation/tests/test_customer_release_ledger.py`: 22, 49, 64, 84, 104, 121, 143, 163
- `src/pages/DecisionSupport.tsx`: 38
- `backend/tools/medtek_closure_audit.py`: 63
- `backend/tools/medtek_reference_readiness.py`: 13

## Final validation

The exploratory paired run completed with both accounting statuses reconciled and
all 34 comparison checks passing. It retained 71,326 records and
316,239.8449677472 demand units. The final suite passed 346 tests and 285 subtests;
the frontend build and diff check passed. See the local `CLOSURE_REPORT.md`,
`paired_2026_base/paired_summary.json` and `reference_readiness.json` under the
evidence directory. All seven KPI slots are retained; TLC, resource utilization,
conditional scoring and preferred network remain unsupported. The separately
supplied financial bridge labels its controls unapproved and provides no genuine
cost acceptance. No source assumptions were promoted to operational evidence.


## Portable audit CLI

Set `MEDTEK_TRIAL_RUNNER` and `MEDTEK_SCENARIO_PACKAGE` to the authorized runner and scenario ZIP at any chosen location. The scenario path is required and validated before importing the runner. The audit's physical calculations and validation rules are unchanged. To validate paths without importing the runner or executing any simulation, use:

```sh
python backend/tools/medtek_closure_audit.py \
  --trial-runner "$MEDTEK_TRIAL_RUNNER" \
  --scenario-package "$MEDTEK_SCENARIO_PACKAGE" \
  --output "$MEDTEK_AUDIT_OUTPUT" \
  --variant base --exploratory-test --validate-inputs-only
```

The full physical audit is optional historical reproduction and executes simulation; do not run it to verify portability of the already frozen 2026 workload. Focused synthetic tests verify that the selected scenario path reaches the existing loader. The CLI path-validation mode alone does not claim physical comparison checks were rerun.
