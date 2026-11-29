"""Read-only input analysis. Only a NEW explicit evidence directory is written.

No production runner/forecast imports, simulation calls, or output replacement.
Run as a module with --inputs and --evidence-dir; no implicit input locations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from analytics.simulation.direct_supplier_hub_engine import TRUE
from analytics.simulation.direct_supplier_hub_readiness import audit_demand_coverage


def write_coverage_evidence(inputs: Path, evidence_dir: Path):
    names = ['SIM_DEMAND_INPUT.csv', 'SIM_HUB_REGION_MAP.csv', 'SIM_INVENTORY_POLICY.csv',
             'SIM_SATELLITE_PRODUCT_POLICY.csv']
    frames = {name: pd.read_csv(inputs / name, dtype=str, keep_default_na=False) for name in names}
    demand = frames[names[0]]
    eligible = demand[demand.Simulation_Eligible_Flag.str.upper().isin(TRUE)].copy()
    evidence = audit_demand_coverage(eligible, frames[names[1]], frames[names[2]])
    tiny = evidence.allocations[evidence.allocations.Precision_Status.ne('SUPPORTED')].copy()
    # Preserve original input decimal strings beside the unchanged binary products.
    raw = eligible[['Product_ID', 'Region', 'Forecast_Week', 'Regional_Forecast_Qty']]
    shares = frames[names[1]]
    shares = shares[shares.Scenario.eq('DECENTRALIZED') & shares.Active_Flag.str.upper().isin(TRUE)]
    tiny = tiny.merge(raw, on=['Product_ID', 'Region', 'Forecast_Week'], validate='many_to_one').merge(
        shares[['Region', 'Primary_Hub', 'Allocation_Share']], left_on=['Region', 'Hub_ID'],
        right_on=['Region', 'Primary_Hub'], validate='many_to_one')
    tiny['Allocated_Qty_Hex'] = tiny.Required_Qty.map(float.hex)
    uncovered = evidence.product_hubs[~evidence.product_hubs.Required_Ready_Policy & evidence.product_hubs.Hub_ID.ne('MANILA')]
    eligibility = frames[names[3]][['Product_ID', 'Product_Subcategory_2025', 'Active_Sales_Months_2025',
        'Fast_Moving_Flag', 'Satellite_Eligible_Flag', 'Eligibility_Source', 'Eligibility_Status', 'Fast_Moving_Min_Active_Months']]
    uncovered = uncovered.merge(eligibility, on='Product_ID', how='left', validate='many_to_one')
    summary = dict(
        Status='NOT_READY', Topology_Status='INACTIVE', Production_Simulation_Executed=False,
        Eligible_Source_Rows=len(eligible), Hub_Allocation_Rows=len(evidence.allocations),
        Source_Quantity=math.fsum(eligible.Regional_Forecast_Qty.astype(float)),
        Allocated_Quantity=math.fsum(evidence.allocations.Required_Qty),
        Per_Source_Conservation=bool(evidence.source_reconciliation.Conserved.all()),
        Precision_Blocked_Allocations=len(tiny), Precision_Source_Rows=len(tiny[['Product_ID', 'Region', 'Forecast_Week']].drop_duplicates()),
        Precision_Quantity=math.fsum(tiny.Required_Qty),
        Uncovered_Regional_Product_Hubs=len(uncovered), Affected_Allocations=int(uncovered.Allocation_Rows.sum()),
        Missing_Stocking_Policy_Rows=int(uncovered.Stocking_Policy_Classification.eq('MISSING_POLICY_ROW').sum()),
        Policy_Classes=uncovered.Stocking_Policy_Classification.value_counts().to_dict(),
        Product_Eligibility_Reasons=uncovered.Eligibility_Status.fillna('MISSING').value_counts().to_dict(),
        Inputs_SHA256={name: hashlib.sha256((inputs / name).read_bytes()).hexdigest() for name in names},
        Approval_Note='Legacy stocking/fallback flags do not approve direct lanes or new-scenario Manila routing.',
        TLC_Status='NOT_READY', Resource_Utilization_Status='NOT_READY', Final_Recommendation_Status='NOT_READY')
    # Existence check prevents overwriting either historical evidence or outputs.
    # Reject production data trees even if a child path does not yet exist.
    repo_backend = Path(__file__).resolve().parents[2]
    forbidden = repo_backend / 'data'
    target = evidence_dir.resolve()
    if target == forbidden or forbidden in target.parents or inputs.resolve() == target or inputs.resolve() in target.parents:
        raise ValueError('Evidence must be outside production data/input trees.')
    target.mkdir(parents=True, exist_ok=False)
    tiny.to_csv(target / 'precision_allocations.csv', index=False, float_format='%.17g')
    uncovered.to_csv(target / 'uncovered_product_hubs.csv', index=False, float_format='%.17g')
    evidence.allocations.groupby(['Region', 'Hub_ID']).agg(
        Allocation_Rows=('Requirement_ID', 'size'), Allocated_Qty=('Required_Qty', math.fsum)).reset_index().to_csv(
        target / 'regional_allocation_summary.csv', index=False, float_format='%.17g')
    (target / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--evidence-dir', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_coverage_evidence(args.inputs, args.evidence_dir), indent=2))


if __name__ == '__main__':
    main()
