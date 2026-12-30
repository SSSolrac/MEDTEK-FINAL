"""Export private, unapproved cross-unit observations for review. Never apply factors."""
import argparse
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

from openpyxl import load_workbook

SALES_SHA = '803ba38671a6b82581cb5788fc55583c6713a73cb5d42f92f4b55abe5242a257'
UNITS_SHA = '63d38c6ad939111076e02417f885c18300fc5c426603f56e2fdb44ac76e486e5'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def audit(sales, units):
    if digest(sales) != SALES_SHA or digest(units) != UNITS_SHA:
        raise ValueError('Source identity mismatch')
    base = {}
    with units.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            codes = json.loads(row['Selected_2025_Base_UOMs'])
            if (len(codes) == 1 and codes[0] in json.loads(row['Simulation_UOMs'])
                    and row['Unique_Base_UOM_Master_Row'] == 'True'
                    and row['Master_UOM_Or_Physical_Flag_Conflict'] == 'False'):
                base[row['Product_ID']] = codes[0]
    book = load_workbook(sales, read_only=True, data_only=True)
    evidence, invalid = defaultdict(lambda: defaultdict(set)), set()
    try:
        rows = book['2025'].values
        header = list(next(rows))
        fields = ['invoice_item_id', 'invoice_id', 'invoice_item_quantity',
                  'invoice_item_quantity_uom_item_base', 'uom_code', 'uom_qty',
                  'uom_base', 'UOM_Consistency_Flag', 'Forecast_Eligible_Flag']
        indices = [header.index(k) for k in fields]
        for row in rows:
            sku, invoice, q, qb, source, factor, target, flag, eligible = [row[i] for i in indices]
            if not isinstance(sku, str) or sku not in base or target != base[sku] or source == target:
                continue
            if eligible not in (True, 'True') or flag not in (False, 'False') or not source or not invoice:
                continue
            key = (sku, target, source)
            try:
                q, qb, factor = (Decimal(str(v)) for v in (q, qb, factor))
                if (not all(v.is_finite() and v > 0 for v in (q, qb, factor))
                        or abs(qb - q * factor) > max(abs(qb) * Decimal('1e-9'), Decimal('1e-9'))):
                    invalid.add(key)
                    continue
                evidence[key][factor].add(str(invoice))
            except (InvalidOperation, ValueError, TypeError):
                invalid.add(key)
    finally:
        book.close()
    return [(sku, target, source, str(next(iter(ratios))), len(next(iter(ratios.values()))))
            for (sku, target, source), ratios in sorted(evidence.items())
            if (sku, target, source) not in invalid and len(ratios) == 1
            and len(next(iter(ratios.values()))) >= 2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sales', 'units', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    rows = audit(args.sales, args.units)
    with args.output.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['Product_ID', 'Base_Unit', 'Transaction_Unit', 'Observed_Base_Per_Transaction_Unit',
                         'Distinct_Invoice_Count', 'Status', 'Sales_SHA256', 'Units_SHA256'])
        for row in rows:
            writer.writerow([*row, 'OBSERVED_NOT_APPROVED', SALES_SHA, UNITS_SHA])
    print(f'{len(rows)} observed candidates exported for private review; no conversions approved')


if __name__ == '__main__':
    main()
