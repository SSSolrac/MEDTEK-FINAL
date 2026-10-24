"""Local-only reference bridge. Candidate values never become accepted costs."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

import pandas as pd


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--audit-output', type=Path, required=True)
    ap.add_argument('--references', type=Path, required=True)
    ap.add_argument('--scenario-package', type=Path, required=True)
    args = ap.parse_args()
    root = args.audit_output.expanduser().resolve()
    repo = Path(__file__).resolve().parents[2]
    if root == repo or repo in root.parents:
        ap.error('Private reports must remain outside Git')
    with zipfile.ZipFile(args.references.expanduser()) as z:
        def read(suffix):
            name = next(n for n in z.namelist() if n.endswith(suffix))
            data = z.read(name)
            import io
            return pd.read_csv(io.BytesIO(data), keep_default_na=False), hashlib.sha256(data).hexdigest()
        weights, whash = read('SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL.csv')
        products, vhash = read('SIM_PRODUCT_MASTER.csv')
        operating, ohash = read('SIM_OPERATING_COST_REFERENCE.csv')
    def true(series):
        return series.astype(str).str.upper().isin(['TRUE', '1', 'YES'])
    weights['Reference_Weight_Ready'] = true(weights.Shipping_Weight_Ready_Flag)
    weights['Reference_Client_Validated'] = true(weights.Client_Validated_Flag)
    products['Candidate_Unit_Value_PHP'] = pd.to_numeric(products.Unit_Cost, errors='coerce')
    products['Candidate_Value_Reference_Ready'] = true(products.Cost_Ready_Flag)
    currency_ok = (~products.Cost_Source.eq('PRODUCT_MASTER_READY_PURCHASE_PRICE')
                   | products.Source_Purchase_Currency.astype(str).str.upper().eq('PHP'))
    products.loc[~currency_ok, 'Candidate_Value_Reference_Ready'] = False
    assert not weights.Product_ID.duplicated().any(), 'Ambiguous weight reference'
    assert not products.duplicated(['Product_ID', 'UOM']).any(), 'Ambiguous value reference'
    # A product with multiple UOMs cannot be mapped from an exposure lacking UOM.
    ambiguous = products.Product_ID.duplicated(keep=False)
    values = products[~ambiguous][['Product_ID', 'UOM', 'Candidate_Unit_Value_PHP',
        'Candidate_Value_Reference_Ready', 'Cost_Source']]
    with zipfile.ZipFile(args.scenario_package.expanduser()) as source:
        name = ('backend/audit_evidence/stage1_supplier_inventory_20261021/'
                'stage1b_design/revision/common/demand.csv')
        demand = pd.read_csv(source.open(name), keep_default_na=False)
    demand_products = demand[['Product_ID']].drop_duplicates().merge(
        weights, on='Product_ID', how='left', validate='one_to_one')
    demand_products['Scenario_Acceptance'] = 'NOT_SUPPLIED'
    demand_products.to_csv(root / 'candidate_frozen_demand_weight_bridge.csv', index=False)
    missing_demand = demand_products[~demand_products.Reference_Weight_Ready.eq(True)]
    missing_demand.to_csv(root / 'missing_weight_ready_demand_products.csv', index=False)
    summaries = {}
    for directory in root.iterdir():
        if not directory.is_dir() or not (directory / 'event_catalog.csv').exists():
            continue
        catalog = pd.read_csv(directory / 'event_catalog.csv')
        inventory = pd.read_csv(directory / 'physical_inventory_exposure.csv')
        movement = catalog.merge(weights, on='Product_ID', how='left', validate='many_to_one')
        movement['Scenario_Acceptance'] = 'NOT_SUPPLIED'
        movement.to_csv(directory / 'candidate_shipping_reference_bridge.csv', index=False)
        missing = movement[~movement.Reference_Weight_Ready.eq(True)]
        missing.to_csv(directory / 'missing_weight_ready_movement_references.csv', index=False)
        unvalidated = movement[~movement.Reference_Client_Validated.eq(True)]
        unvalidated.to_csv(directory / 'unvalidated_weight_movement_references.csv', index=False)
        exposure = inventory[inventory.Inventory_Quantity_Day_Area.gt(0)].merge(
            values, on='Product_ID', how='left', validate='many_to_one')
        ready = (exposure.Candidate_Value_Reference_Ready.eq(True)
                 & exposure.Candidate_Unit_Value_PHP.gt(0))
        exposure['Scenario_Acceptance'] = 'NOT_SUPPLIED'
        exposure.to_csv(directory / 'candidate_positive_inventory_value_bridge.csv', index=False)
        exposure[~ready].to_csv(directory / 'missing_reference_positive_inventory_values.csv', index=False)
        summaries[directory.name] = dict(
            Movement_Products=catalog.Product_ID.nunique(),
            Missing_Weight_Ready_Movement_Products=missing.Product_ID.nunique(),
            Unvalidated_Weight_Movement_Products=unvalidated.Product_ID.nunique(),
            Positive_Inventory_States=len(exposure), Missing_Reference_Valued_Exposure_States=int((~ready).sum()),
            Known_Reference_Value_Quantity_Days_PHP=math.fsum(
                exposure.loc[ready, 'Inventory_Quantity_Day_Area'] * exposure.loc[ready, 'Candidate_Unit_Value_PHP']),
            Financial_Interpretation='PARTIAL_INVENTORY_VALUE_DAY_PROXY_NOT_HOLDING_COST_OR_TLC',
            Accepted_Scenario_Cost_Inputs='NOT_SUPPLIED')
    operating.to_csv(root / 'candidate_operating_references.csv', index=False)
    report = dict(Status='NOT_READY', Source_SHA256=dict(Weights=whash, Values=vhash, Operating=ohash),
        Scenarios=summaries, Reference_Operating_Rows=len(operating),
        Frozen_Demand_Products=len(demand_products), Missing_Weight_Ready_Demand_Products=len(missing_demand),
        Blockers=['No scenario-specific nine-table cost contract or input-bound acceptance',
            'Regional supplier origins and modes remain hypothetical',
            'No accepted shipment consolidation/provider/package rules or complete 2026 PHP tariff boundaries',
            'Shipping physics require complete KG/CBM and UOM coverage plus client validation',
            'All positive inventory quantity-day states require supported values and accepted holding rate exclusions',
            'Facility/payroll/other allocations require full 364-day scenario/hub scope and common/incremental review',
            'Busy and available resource HOURS require workload-bound capacity evidence',
            'Seven-KPI fixed common normalization and sensitivity acceptance are not supplied'],
        Sensitivity_Status='NOT_READY', Preferred_Network=None,
        Required_Sensitivity_Dimensions=['regional inbound', 'customer delivery', 'holding', 'facility', 'supplier lead time'])
    (root / 'reference_readiness.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
