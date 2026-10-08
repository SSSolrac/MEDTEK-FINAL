"""Explicit model-ready annual sales contract, shared by upload and execution."""
from datetime import date, datetime
import math
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from openpyxl import load_workbook

DATASETS = {f'SALES_{year}': f'Sales_MODEL_READY_{year}.xlsx' for year in range(2021, 2026)}
REQUIRED_SALES_COLUMNS = {
    'invoice_date', 'invoice_item_id', 'invoice_item_quantity_uom_item_base',
    'Forecast_Eligible_Flag', 'region_(sales)', 'subcategory', 'Data_Origin',
    'customer_id', 'finalCustID', 'customer_name', 'Location_Code', 'territory_(sales_new)',
}
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 512 * 1024 * 1024


class SourceValidationError(ValueError):
    pass


def validate_sales_file(path: Path, dataset_id: str, known_products=None):
    if dataset_id not in DATASETS:
        raise SourceValidationError('Unsupported dataset identifier. Use SALES_2021 through SALES_2025.')
    if path.suffix.lower() != '.xlsx' or not 0 < path.stat().st_size <= MAX_UPLOAD_BYTES:
        raise SourceValidationError('Expected a nonempty .xlsx workbook no larger than 100 MiB.')
    try:
        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise SourceValidationError('Workbook expanded content exceeds the supported size.')
            if any('vbaproject' in name.lower() or 'externallinks/' in name.lower() for name in archive.namelist()):
                raise SourceValidationError('Macro/external-link workbooks are not supported.')
        book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except (BadZipFile, OSError, ValueError, KeyError) as exc:
        raise SourceValidationError('File is not a readable supported Excel workbook.') from exc
    year = int(dataset_id[-4:])
    count, eligible, products = 0, 0, set()
    rows = None
    try:
        sheet = book.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        headers = list(next(rows, ()))
        if len(headers) != len(set(headers)) or not REQUIRED_SALES_COLUMNS.issubset(headers):
            raise SourceValidationError('Sales schema is missing required columns or has duplicate headers.')
        positions = {name: headers.index(name) for name in REQUIRED_SALES_COLUMNS}
        for values in rows:
            if not any(value is not None for value in values):
                continue
            count += 1
            row = {name: values[index] if index < len(values) else None for name, index in positions.items()}
            flag = row['Forecast_Eligible_Flag']
            # Existing forecasting code uses concrete boolean eligibility. Do
            # not accept textual flags that would later be silently excluded.
            if flag is not None and flag not in {True, False, 0, 1}:
                raise SourceValidationError(f'Row {count + 1} must use a boolean/numeric eligibility flag.')
            if flag not in {True, 1}:
                continue
            when = row['invoice_date']
            try:
                when = when if isinstance(when, (date, datetime)) else datetime.fromisoformat(str(when))
                quantity = float(row['invoice_item_quantity_uom_item_base'])
            except (TypeError, ValueError):
                raise SourceValidationError(f'Eligible row {count + 1} has an invalid date or quantity.') from None
            product = str(row['invoice_item_id'] or '').strip()
            if when.year != year or not math.isfinite(quantity) or quantity < 0 or not product:
                raise SourceValidationError(f'Eligible row {count + 1} has a wrong year, missing product or invalid quantity.')
            eligible += 1
            products.add(product)
        if not count:
            raise SourceValidationError('Sales workbook has no data rows.')
    finally:
        if rows is not None:
            rows.close()
        book.close()
    return {'dataset_id': dataset_id, 'rows': count, 'eligible_rows': eligible, 'products': sorted(products),
            'catalog_unmatched_products': sorted(products - known_products) if known_products is not None else []}
