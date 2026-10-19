# Phase 2A: proposed direct supplier-to-hub contract

## Scope and approval status

`SUPPLIER_DIRECT_TO_HUB` is a proposed alternative, not an approved description
of MedTek's operations. The earlier clarification supported Manila-first
replenishment. Both client and adviser must explicitly confirm the alternative:

```
Supplier -> Manila and designated regional hubs -> applicable customers
```

Scenario identity: `PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB`.
Contract version: Phase 2A (the schema in `direct_supplier_hub_contract.py`).

The existing `CENTRALIZED` and `DECENTRALIZED` configurations, their engine
behavior, weekly forecasting, demand allocation and customer-delivery costing
are unchanged. The new contract is deliberately separate from
`SIM_SCENARIO_CONFIG.csv`, existing inbound support references, production input
builders, validators and runners. Nothing reads or writes production files.
No frontend diagram is changed. No operational direct-import code is provided.

## Validation interface and safety boundary

Import from `analytics.simulation.direct_supplier_hub_contract`:

```python
config = draft_topology_config()   # fresh inactive proposal; no selected hubs
lanes = empty_inbound_lanes()      # header/schema only; no example rates
result = validate_direct_supplier_hub_contract(
    config, lanes,
    supplier_origins=supplied_supplier_origins,
    product_master=supplied_product_master,
    product_groups=supplied_group_membership,       # optional if unused
    assumption_register=supplied_proposal_register, # optional if unused
)
report = result.report
```

All inputs are pandas DataFrames. No argument has a production-file fallback.
Inputs are not modified. `result.report` uses the existing `Check_ID`, `Category`,
`Severity`, `Status`, `Details` columns and works with the existing `blockers()`
helper. Failures have severity `BLOCKER`. Schema defects are reported explicitly.

`contract_status` is `NOT_READY` until all evidence checks pass, then `COMPLETE`.
This is structural evidence completeness, not proof of source authenticity,
physical feasibility, executable rate arithmetic or operational readiness.
An authorized reviewer must inspect the actual evidence and approval scope.

`topology_status` is **always INACTIVE** and `operational_status` is **always
NOT_READY**, including for a complete approved contract. `Active_Flag=True` is
an explicit blocker, not an activation request. `activation_blockers` always
identifies outstanding operational implementation and separate TLC/resource/
recommendation validation. This validator never returns operational READY.

## Input schema

Column tuples in the module are the authoritative machine-readable schema.
Do not put draft rows in existing production CSVs or repurpose the existing
Manila-first assumption rows. IDs are exact, case-sensitive references after
trimming whitespace. JSON fields contain arrays of unique nonblank strings;
use `[]` explicitly when a collection is unused, never comma-delimited strings
or wildcards. No selected destinations, rates or lead times are defaulted.

### Proposal (`CONFIG_COLUMNS`)

Exactly one row:

| Columns | Required meaning |
|---|---|
| `Scenario_ID`, `Topology` | Exact separate identities above; cannot replace `DECENTRALIZED`. |
| `Active_Flag` | Explicit false; remains inactive throughout Phase 2A. |
| `Receiving_Hubs_JSON` | Manila plus at least one explicitly designated regional hub. Current permissible inventory locations are MANILA, CEBU, CDO, DAVAO. This is an allowed-location constraint, not designation or approval. |
| `Client_Approval_Status`, `Client_Approval_Reference`, `Client_Approved_By` | Explicit APPROVED status, signed/minuted evidence and named client approver. |
| `Adviser_Approval_Status`, `Adviser_Approval_Reference`, `Adviser_Approved_By` | Independent explicit APPROVED status, reference and adviser identity. |
| `Approval_Scope_Reference` | Document identifies topology/version, lane IDs, product scope, shipment policies and inventory/fallback policies. Approval of earlier Manila-first operations does not approve this alternative. |

### Supplier-origin reference (`SUPPLIER_COLUMNS`)

`Supplier_ID`, `Supplier_Origin_ID`, `Origin_Description` identify each actual
supplier shipping location. Supplier/origin pairs must be unique and nonblank.
The description must establish the physical origin; destination warehouse names
or domestic stock-transfer origins are not supplier-origin evidence.

### Inbound lanes (`LANE_COLUMNS`)

One row per unambiguous supplier/origin/destination/mode/product scope:

| Columns | Data MedTek must provide |
|---|---|
| `Lane_ID`, `Topology`, `Origin_Type` | Unique lane identifier, exact proposed topology and `SUPPLIER`. |
| `Supplier_ID`, `Supplier_Origin_ID`, `Receiving_Hub` | Valid supplier-origin pair and explicitly designated active receiving hub. Every designated hub, including Manila, needs a lane. |
| `Eligible_Product_IDs_JSON`, `Eligible_Product_Groups_JSON` | At least one explicit eligible product or supplied group. Products must exist with `Simulation_Use=INCLUDE_PHYSICAL_SIM`. |
| `Transport_Mode` | Explicit AIR, SEA or LAND. A generic IMPORT value does not identify mode. |
| `Shipment_Basis` | Actual shipment formation: supplier constraints/MOQs, ordering frequency, packaging, minimums and shipment identity. |
| `Consolidation_Basis` | Whether and how products/orders consolidate, split or share containers; identify supporting evidence. |
| `Chargeable_Quantity_Basis` | Weight, chargeable weight, CBM, container or shipment measurement rules and units. |
| `Freight_Rate`, `Freight_Currency`, `Freight_Rate_Unit` | Explicit finite positive rate, uppercase three-letter currency and PER_SHIPMENT / PER_KG / PER_CBM / PER_CONTAINER. No currency conversion or rate arithmetic is performed here. |
| `Freight_Calculation_Basis` | Document the full formula, minimums, rounding, tiers, surcharges, tax, currency/FX treatment, validity dates and source quote/invoice. A positive number alone does not validate a freight formula. |
| `Cost_Reference_Class` | Must be SUPPLIER_INBOUND_LANE. Transfer references are inadmissible. |
| `Supplier_Processing_Days`, `Transport_Days`, `Customs_Days` | Separate finite durations in days. Transport must be positive; processing/customs may explicitly be zero only with evidence. No Manila 60-day import or 1–2/10–15-day domestic range is copied. |
| `Zero_Lead_Time_Evidence` | Conditional evidence identifying why any zero processing/customs duration applies. Otherwise blank is permitted. |
| `Duties_Boundary`, `Brokerage_Boundary`, `Receiving_Boundary` | Each must be SEPARATE, INCLUDED_IN_FREIGHT, INCLUDED_IN_PRODUCT_COST or NOT_APPLICABLE. |
| `Duties_Cost`, `Brokerage_Cost`, `Receiving_Cost` | For SEPARATE only: explicit finite nonnegative amounts. Zero is accepted only as an explicitly supplied amount with component evidence; never inferred. For all other boundaries: leave blank to prevent double counting. |
| `Duties_Evidence`, `Brokerage_Evidence`, `Receiving_Evidence` | Required for every boundary, including included components, zero amounts and non-applicability. Cite tariffs/quotes/invoices and the receiving process as applicable. |
| `Boundary_Cost_Basis` | State each component's currency, amount/formula basis, units, taxes and shipment/product allocation. Quantified separate amounts must use Freight_Currency; document any source-currency conversion. Percentages belong in the documented formula, not unexplained currency amounts. |
| `Landed_Cost_Overlap_Review_Reference` | Review against product purchase/landed costs and freight inclusion, resolving duties/brokerage/receiving overlap. |
| `Evidence_Source` | Dedicated supplier-lane source locator with document/version/date/page or sheet. Known stock-transfer / route-parameter-master source names are rejected. Renaming an inappropriate source does not validate it; reviewers must inspect content. |
| `Approval_Status`, `Approval_Reference`, `Approved_By` | Explicit approved lane evidence and approver, covered by both topology approvals. CLIENT_PROVIDED alone is not approval. |
| `Assumption_Parameters_JSON` | All relied-upon assumption IDs, or explicit `[]` if none. Undeclared assumptions cannot be inferred by the validator. |

The preparatory contract conservatively blocks overlapping product scopes on the
same supplier/origin/hub/mode even when lane IDs differ: resolve the shipment or
allocation rule before allowing alternative quotes on the same lane.

### Product-group membership (`GROUP_COLUMNS`)

`Product_Group_ID`, `Product_ID`: explicit unique membership pairs. Every member
must be an eligible physical product. Group names never imply product membership.
No forecasting classification or demand allocation is changed.

### Proposal assumption register (`ASSUMPTION_COLUMNS`)

Uses existing conventions `Parameter`, `Value`, `Unit`, `Source`, `Status`,
`Applied_Flag`, with mandatory approval evidence `Approval_Reference`,
`Approved_By` for referenced assumptions. Parameters must be unique/nonblank.
Approved statuses are APPROVED, CLIENT_APPROVED, MEDTEK_APPROVED or
ADVISER_APPROVED. PROPOSED/PENDING/CLIENT_PROVIDED is insufficient.

Referenced assumptions require a value, unit, source and explicit approval.
`Applied_Flag` must remain explicitly false in Phase 2A, even after approval.
Do not alter the current production assumption register to satisfy this contract.

## Explicit blockers

- Missing schema columns, absent lanes or ambiguous proposal identity.
- Missing client/adviser approval, approvers, references or approval scope.
- Attempted activation, unsupported/non-moving/undesignated receiving hubs,
  missing destination lanes, unknown supplier origins or duplicate keys.
- Unknown/excluded products, missing groups, malformed eligibility arrays or
  overlapping lane/product scopes.
- Missing/invalid freight, mode, currency, rate unit, shipment/consolidation
  basis, transit or processing/customs evidence; missing values never become zero.
- Transfer-replenishment rate classes or recognizable stock-transfer sources.
- Unresolved cost boundaries, duplicate included costs, missing separate amounts,
  missing component evidence or absent landed-cost overlap review.
- Missing/unknown/unapproved/already-applied referenced assumptions.

These are proposal-contract blockers only. They are not injected into validation
of existing Manila-first runs. Even after clearing them, direct operations stay
blocked pending a separately reviewed implementation.

## Client/adviser decisions and later operational work

Confirm which suppliers, products and hubs can receive directly; identify ports,
Incoterms/importer responsibilities and customs routing. Clarify whether bypass
means bypassing Manila warehouse rather than bypassing a Manila port. Confirm
opening stock/pipeline, review policy, target coverage, emergency transfers,
stocking eligibility, customer fallback and service commitments. Existing domestic
mode shares and two-month inventory targets are not automatically approved for
direct imports. Supply documented transit variability and receiving/handling
times, costs and capacity before modeling their operational effects.

Later work requires destination-aware supplier ordering/receipts, inventory and
pipeline conservation, validated executable shipment costing, customs/receiving
handling, topology-specific engine/input validation and versioned run evidence.
The old assumption of identical Supplier->Manila exposure across scenarios must
be revalidated; unknown inbound costs cannot cancel after routes change.

Keep weekly forecasts and forecast-demand allocations unchanged. Preserve the
3PL document-provenance safeguards and provisional shipment conversion. Preserve
all production datasets and completed outputs; use isolated references and output
locations for any later evaluation. Update frontend diagrams only with the later
approved topology. Strict TLC, resource utilization and final recommendation
remain NOT_READY until separately supported and validated.

## Focused verification

From `backend`, with dependencies already installed:

```
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest \
  analytics.simulation.tests.test_direct_supplier_hub_contract \
  analytics.simulation.tests.test_validation \
  analytics.simulation.tests.test_customer_delivery_provenance \
  tests.test_governed_assumptions
```

Fixtures are synthetic and in-memory or temporary-directory based. No preparation
main, forecast pipeline, operational simulation or production import is run.
