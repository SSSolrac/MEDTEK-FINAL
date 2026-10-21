"""Recover established lineage in copies. Never manufacture cost approval or rates.

API callers supply explicit reference tables; the read-only local adapter is for
preparation/readiness only and is never invoked by simulation execution.
"""
from importlib import import_module
from pathlib import Path
import math

import pandas as pd

from analytics.data_preparation.billing_provenance import PROVENANCE_COLUMNS


def _frame(value):
    return value.copy(deep=True) if isinstance(value, pd.DataFrame) else pd.DataFrame(value)


def recover_evidence(tables):
    frames = {name: _frame(value) for name, value in tables.items()}
    summary = dict(Product_Cost_Sources_Recovered=0, Currency_Readiness_Blocked=0,
                   Route_Provenance_Rows_Recovered=0, Blockers=[])
    products = frames.get('product_master', pd.DataFrame())
    reference = frames.get('product_cost_reference', pd.DataFrame())
    required = {'New Product Id', 'UOM', 'Landed Cost', 'Landed_Cost_Status'}
    if not products.empty and {'Product_ID', 'UOM', 'Unit_Cost'}.issubset(products):
        if 'Cost_Source' not in products:
            products['Cost_Source'] = pd.Series(pd.NA, index=products.index, dtype=object)
        products['Cost_Source'] = products.Cost_Source.astype(object)
        if required.issubset(reference):
            # Exact full product/UOM identity; ambiguous references are blockers.
            duplicates = reference.duplicated(['New Product Id', 'UOM'], keep=False)
            if duplicates.any():
                summary['Blockers'].append('AMBIGUOUS_PRODUCT_UOM_COST_REFERENCE')
            lookup = reference.loc[~duplicates].set_index(['New Product Id', 'UOM'])
            for index, row in products.iterrows():
                key = (row.Product_ID, row.UOM)
                if key not in lookup.index or pd.notna(row.Cost_Source) and str(row.Cost_Source).strip():
                    continue
                ref = lookup.loc[key]
                value = pd.to_numeric(ref['Landed Cost'], errors='coerce')
                if pd.notna(value) and math.isfinite(value) and value > 0 and ref.Landed_Cost_Status == 'VALID' and row.Unit_Cost == value:
                    products.at[index, 'Cost_Source'] = 'PRODUCT_MASTER_LANDED_COST'
                    summary['Product_Cost_Sources_Recovered'] += 1
        # The generic READY purchase-price lineage supplies no FX conversion.
        # Unknown/non-PHP currency cannot be accepted as local currency.
        unsupported = products.Cost_Source.eq('PRODUCT_MASTER_READY_PURCHASE_PRICE') & ~products.get(
            'Source_Purchase_Currency', pd.Series('', index=products.index)).fillna('').astype(str).str.strip().str.upper().eq('PHP')
        if unsupported.any():
            products.loc[unsupported, 'Cost_Ready_Flag'] = False
            products.loc[unsupported, 'Cost_Evidence_Blocker'] = 'PURCHASE_CURRENCY_OR_DOCUMENTED_LCY_CONVERSION_REQUIRED'
            summary['Currency_Readiness_Blocked'] = int(unsupported.sum())
            summary['Blockers'].append('PURCHASE_CURRENCY_OR_DOCUMENTED_LCY_CONVERSION_REQUIRED')
    routes = frames.get('route_master', pd.DataFrame())
    transactions = frames.get('billing_transactions', pd.DataFrame())
    keys = ['Origin', 'Destination', 'Transport_Mode', 'Logistics_Provider']
    source_keys = ['Origin_Normalized', 'Destination_Normalized', 'Transport_Mode_Normalized', 'Logistics_Provider_Normalized']
    if not transactions.empty and not routes.empty and set(keys + ['Movement_Type', 'Historical_Shipment_Count', 'Typical_Cost']).issubset(routes):
        required_billing = set(source_keys + ['Route_ID', 'Cost_Reference_Use_Flag', 'Document_Type',
            'Billing_Amount', 'Shipment_Quantity', 'Actual_Weight', 'Volumetric_Weight_or_CBM',
            'Air_Chargeable_Weight_Reference', 'Air_Cost_Per_Chargeable_Weight', 'Shipment_Date'])
        if not required_billing.issubset(transactions.columns):
            raise ValueError('Billing recovery requires the cleaned transaction evidence schema.')
        # Use the established document classifier/statistics, including dedup flag.
        if not transactions.Cost_Reference_Use_Flag.map(lambda v: isinstance(v, bool)).all():
            raise ValueError('Billing Cost_Reference_Use_Flag must contain explicit booleans.')
        reference = import_module('analytics.data_preparation.3pl_billing_preparation').build_route_cost_reference(transactions)
        if reference.duplicated(source_keys).any():
            raise ValueError('Ambiguous 3PL route/provider evidence.')
        lookup = reference.set_index(source_keys)
        for column in PROVENANCE_COLUMNS:
            if column not in routes:
                routes[column] = pd.Series(pd.NA, index=routes.index, dtype=object)
            routes[column] = routes[column].astype(object)
        for index, row in routes.iterrows():
            key = tuple(row[k] for k in keys)
            if row.Movement_Type != 'DELIVERY_FREIGHT' or key not in lookup.index:
                continue
            ref = lookup.loc[key]
            # CSV serialization / even-sample median arithmetic can differ by
            # one binary ULP. This reconciles representation, never currency rounding.
            a, b = float(row.Typical_Cost), float(ref.Median_3PL_Billing_Amount)
            equal_cost = math.isfinite(a) and math.isfinite(b) and abs(a-b) <= max(math.ulp(a), math.ulp(b))
            if row.Historical_Shipment_Count != ref.Historical_Shipment_Count or not equal_cost:
                summary['Blockers'].append('STALE_ROUTE_REFERENCE_RECONCILIATION_REQUIRED')
                continue
            conflict = any(pd.notna(row[c]) and str(row[c]).strip() not in {'', 'MISSING_DOCUMENT_PROVENANCE'}
                           and not (pd.isna(ref[c]) and pd.isna(row[c])) and row[c] != ref[c] for c in PROVENANCE_COLUMNS)
            if conflict:
                summary['Blockers'].append('CONFLICTING_ROUTE_PROVENANCE')
                continue
            changed = False
            for column in PROVENANCE_COLUMNS:
                if pd.isna(row[column]) or str(row[column]).strip() in {'', 'MISSING_DOCUMENT_PROVENANCE'}:
                    routes.at[index, column] = ref[column]
                    changed = changed or pd.notna(ref[column])
            summary['Route_Provenance_Rows_Recovered'] += int(changed)
    summary['Blockers'] = sorted(set(summary['Blockers']))
    summary['Recovery_Basis'] = 'EXACT_EXISTING_VALUES_AND_KEYS; NO_RATE_REPLACEMENT_OR_APPROVAL'
    return frames, summary


def recover_existing_inputs(data_directory):
    """Read frozen local sources, returning recovered copies and aggregate counts."""
    root = Path(data_directory)
    tables = {
        'product_master': pd.read_csv(root / 'outputs/simulation_inputs/SIM_PRODUCT_MASTER.csv'),
        'route_master': pd.read_csv(root / 'outputs/simulation_inputs/SIM_ROUTE_PARAMETER_MASTER.csv'),
        'billing_transactions': pd.read_csv(root / 'outputs/3pl/3PL_TRANSACTION_CLEAN.csv'),
        'product_cost_reference': pd.read_excel(root / 'model_ready/product/ProductMaster_MODEL_READY_FINAL.xlsx',
                                               sheet_name='PRODUCT_MASTER_MODEL_READY'),
    }
    return recover_evidence(tables)
