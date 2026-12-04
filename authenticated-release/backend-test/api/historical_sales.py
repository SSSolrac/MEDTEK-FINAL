"""Validated invoice-date historical analytics response contract and source validation."""
from collections import OrderedDict, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import Lock
from zipfile import BadZipFile

SUPPORTED_FROM = date(2021, 1, 1)
SUPPORTED_TO = date(2025, 12, 31)
SOURCE_DIRECTORY = Path(__file__).resolve().parents[1] / "data/model_ready/sales"
DATE_FIELD = "invoice_date"
QUANTITY_FIELD = "invoice_item_quantity_uom_item_base"
REGION_FIELD = "region_(sales)"
CATEGORY_FIELD = "subcategory"
ELIGIBILITY_FIELD = "Forecast_Eligible_Flag"
PRODUCT_FIELD = "invoice_item_id"
SCOPE = "Eligible cleaned sales records across all product groups in the selected period."
QUANTITY_BASIS = "Base-UOM units from invoice_item_quantity_uom_item_base."


class HistoricalEvidenceError(ValueError):
    pass


def calendar_months(start, end):
    current = start.year * 12 + start.month - 1
    last = end.year * 12 + end.month - 1
    return [f"{n // 12:04d}-{n % 12 + 1:02d}" for n in range(current, last + 1)]


def normalized_text(value):
    if value is None:
        return None
    result = " ".join(str(value).split())
    return None if result.lower() in {"", "nan", "none", "<na>", "<missing>"} else result


def eligible(value):
    normalized = str(value).strip().upper()
    if normalized in {"TRUE", "1", "1.0", "YES", "Y"}:
        return True
    if normalized in {"FALSE", "0", "0.0", "NO", "N", "", "NONE", "NAN", "<NA>"}:
        return False
    raise HistoricalEvidenceError("Historical eligibility flag is invalid.")


def invoice_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.strip()).date()
        except ValueError:
            pass
    raise HistoricalEvidenceError("Historical invoice date is invalid.")


def base_quantity(value):
    if isinstance(value, bool):
        raise HistoricalEvidenceError("Historical base-UOM quantity is invalid.")
    try:
        quantity = Decimal(str(value))
    except InvalidOperation:
        raise HistoricalEvidenceError("Historical base-UOM quantity is invalid.") from None
    if not quantity.is_finite() or quantity < 0:
        raise HistoricalEvidenceError("Historical base-UOM quantity must be finite and nonnegative.")
    return quantity


@dataclass
class Totals:
    units: Decimal = Decimal(0)
    records: int = 0
    missing_region: int = 0
    interco: int = 0
    unclassified: int = 0

    def add(self, units, records=1, missing_region=0, interco=0, unclassified=0):
        self.units += units
        self.records += records
        self.missing_region += missing_region
        self.interco += interco
        self.unclassified += unclassified


@dataclass(frozen=True)
class Snapshot:
    cells: tuple
    source_dates: tuple
    sources: tuple


def load_validated_history(paths):
    """Aggregate only the established cleaned-sales eligible rows, never a SKU shortlist."""
    from openpyxl import load_workbook

    from api.historical_workbook import projected_rows

    cells = defaultdict(Totals)
    source_dates = defaultdict(int)
    sources = []
    required = {DATE_FIELD, QUANTITY_FIELD, REGION_FIELD, CATEGORY_FIELD, ELIGIBILITY_FIELD, PRODUCT_FIELD}
    for year, path in paths:
        try:
            workbook = load_workbook(path, read_only=True, data_only=True)
        except (OSError, ValueError, BadZipFile):
            raise HistoricalEvidenceError(f"Historical source workbook cannot be read: {path.name}") from None
        try:
            rows = projected_rows(workbook, required)
            headers = next(rows, ())
            if not required.issubset(headers) or len(set(headers)) != len(headers):
                raise HistoricalEvidenceError(f"Historical source schema is incomplete or ambiguous: {path.name}")
            columns = {field: headers.index(field) for field in required}
            first = last = None
            source_records = included_records = 0
            for row in rows:
                if all(value in (None, "") for value in row):
                    continue
                is_eligible = eligible(row[columns[ELIGIBILITY_FIELD]])
                day = invoice_date(row[columns[DATE_FIELD]])
                if day.year != year:
                    raise HistoricalEvidenceError(f"Invoice dates disagree with the source workbook year: {path.name}")
                source_records += 1
                source_dates[day] += 1
                first = min(first, day) if first else day
                last = max(last, day) if last else day
                if not is_eligible:
                    continue
                if normalized_text(row[columns[PRODUCT_FIELD]]) is None:
                    raise HistoricalEvidenceError(f"An eligible historical row has no product identifier: {path.name}")
                quantity = base_quantity(row[columns[QUANTITY_FIELD]])
                region = normalized_text(row[columns[REGION_FIELD]])
                category = normalized_text(row[columns[CATEGORY_FIELD]])
                missing_region, unclassified = int(region is None), int(category is None)
                region = region.upper() if region else "Unspecified"
                category = category or "Unclassified"
                cells[(day, region, category)].add(quantity, missing_region=missing_region,
                                                   interco=int(region == "INTERCO"), unclassified=unclassified)
                included_records += 1
            if not source_records:
                raise HistoricalEvidenceError(f"Historical source workbook has no record coverage: {path.name}")
            sources.append((path.name, first.isoformat(), last.isoformat(), source_records, included_records))
        except HistoricalEvidenceError:
            raise
        except Exception:
            # Malformed workbook contents are evidence failures, not normal HTTP 500s.
            raise HistoricalEvidenceError(f"Historical source workbook could not be validated: {path.name}") from None
        finally:
            workbook.close()
    return Snapshot(
        tuple((day, region, category, totals.units, totals.records, totals.missing_region, totals.interco, totals.unclassified)
              for (day, region, category), totals in sorted(cells.items())),
        tuple(sorted(source_dates.items())), tuple(sources),
    )


class HistoricalSalesCache:
    """One validated immutable bundle per cache instance; failed loads never replace it as READY."""
    def __init__(self, directory=SOURCE_DIRECTORY):
        self.directory = Path(directory)
        self._entry = None
        self._responses = OrderedDict()
        self._lock = Lock()

    def source_paths(self):
        return tuple((year, self.directory / f"Sales_MODEL_READY_{year}.xlsx")
                     for year in range(SUPPORTED_FROM.year, SUPPORTED_TO.year + 1))

    def fingerprint(self):
        try:
            return tuple((year, str(path.resolve(strict=True)), path.stat().st_size, path.stat().st_mtime_ns)
                         for year, path in self.source_paths())
        except OSError:
            raise HistoricalEvidenceError("All five historical sales workbooks must be available for validated coverage.") from None

    def snapshot(self):
        with self._lock:
            try:
                fingerprint = self.fingerprint()
            except HistoricalEvidenceError:
                self._entry = None
                self._responses.clear()
                raise
            if self._entry is not None and self._entry[0] == fingerprint:
                return self._entry[1]
            self._entry = None
            self._responses.clear()
            snapshot = load_validated_history(self.source_paths())
            if fingerprint != self.fingerprint():
                raise HistoricalEvidenceError("Historical sources changed during validation; retry the request.")
            self._entry = (fingerprint, snapshot)
            return snapshot

    def get(self, start, end):
        snapshot = self.snapshot()
        key = (start, end)
        with self._lock:
            if self._entry is not None and self._entry[1] is snapshot and key in self._responses:
                self._responses.move_to_end(key)
                return deepcopy(self._responses[key])
        try:
            result = historical_response(snapshot, start, end)
        except HistoricalEvidenceError:
            with self._lock:
                if self._entry is not None and self._entry[1] is snapshot:
                    self._entry = None
                    self._responses.clear()
            raise
        with self._lock:
            if self._entry is not None and self._entry[1] is snapshot:
                self._responses[key] = deepcopy(result)
                if len(self._responses) > 8:
                    self._responses.popitem(last=False)
        return result


cache = HistoricalSalesCache()


def historical_cache():
    return cache


def historical_response(snapshot, start, end):
    monthly, regions, categories = defaultdict(Totals), defaultdict(Totals), defaultdict(Totals)
    total = Totals()
    coverage = defaultdict(int)
    covered_dates = []
    # Each invoice day belongs to many region/category cells; format it once.
    months = {day: day.strftime("%Y-%m") for day, _ in snapshot.source_dates}
    for day, records in snapshot.source_dates:
        if start <= day <= end:
            coverage[months[day]] += records
            covered_dates.append(day)
    for day, region, category, units, records, missing_region, interco, unclassified in snapshot.cells:
        if start <= day <= end:
            fields = (units, records, missing_region, interco, unclassified)
            monthly[months[day]].add(*fields)
            regions[region].add(*fields)
            categories[category].add(*fields)
            total.add(*fields)
    if not (sum((t.units for t in monthly.values()), Decimal(0)) ==
            sum((t.units for t in regions.values()), Decimal(0)) ==
            sum((t.units for t in categories.values()), Decimal(0)) == total.units):
        raise HistoricalEvidenceError("Historical unit totals failed reconciliation.")
    expected = calendar_months(start, end)
    missing = sorted(set(expected) - set(coverage))
    notes = [
        "Invoice dates define calendar months; weekly bucket boundaries are not used.",
        "Units include all eligible cleaned historical product groups; no simulation-product eligibility filter is applied.",
        "Unspecified retains missing customer regions; INTERCO is retained separately and is not a geographic region.",
        "Unclassified retains missing product categories. Exceptions are not redistributed.",
        "Source coverage counts observed invoice dates; unit totals use the existing cleaned-sales eligibility flag.",
        "Analytics are served from curated Data Mart tables built from validated historical workbooks and imported monthly CSV records.",
    ]
    if missing:
        notes.append("Months without source record coverage are omitted: " + ", ".join(missing))
    zero_months = [month for month in coverage if monthly[month].records == 0]
    if zero_months:
        notes.append("Source-covered months with no eligible records have verified zero eligible units: " + ", ".join(sorted(zero_months)))
    def availability(has_rows):
        if not has_rows:
            return {"status": "NOT_READY", "reason": "No historical records are available for this section in the selected dates."}
        if missing:
            return {"status": "PROVISIONAL", "reason": "Selected calendar-month source coverage is incomplete; missing months are not filled."}
        return {"status": "READY", "reason": None}
    return {
        "period": {"from": start.isoformat(), "to": end.isoformat()}, "scope": SCOPE,
        "quantityBasis": QUANTITY_BASIS, "regionField": REGION_FIELD, "categoryField": CATEGORY_FIELD,
        "monthly": [{"period": month, "sales": float(monthly[month].units), "recordCount": monthly[month].records,
                     "sourceRecordCount": coverage[month]} for month in sorted(coverage)],
        "regions": [{"name": name, "units": float(t.units), "recordCount": t.records} for name, t in sorted(regions.items())],
        "products": [{"name": name, "units": float(t.units), "recordCount": t.records} for name, t in sorted(categories.items())],
        "quality": {"coveredPeriod": {"from": min(covered_dates).isoformat(), "to": max(covered_dates).isoformat()} if covered_dates else None,
                    "coveredMonths": len(coverage), "expectedMonths": len(expected), "missingMonths": missing,
                    "recordCount": total.records, "sourceRecordCount": sum(coverage.values()),
                    "excludedRecordCount": sum(coverage.values()) - total.records, "totalUnits": float(total.units),
                    "missingRegionRows": total.missing_region, "intercoRows": total.interco,
                    "unclassifiedCategoryRows": total.unclassified, "notes": notes},
        "availability": {"monthly": availability(bool(coverage)), "regions": availability(bool(regions)), "products": availability(bool(categories))},
        "sources": [{"name": name, "periodFrom": first, "periodTo": last, "sourceRecordCount": rows,
                     "eligibleRecordCount": included} for name, first, last, rows, included in snapshot.sources],
    }


def unavailable_response(start, end, reason):
    return {
        "period": {"from": start.isoformat(), "to": end.isoformat()}, "scope": SCOPE,
        "quantityBasis": QUANTITY_BASIS, "regionField": REGION_FIELD, "categoryField": CATEGORY_FIELD,
        "monthly": [], "regions": [], "products": [],
        "quality": {"coveredPeriod": None, "coveredMonths": None, "expectedMonths": len(calendar_months(start, end)),
                    "missingMonths": None, "recordCount": None, "sourceRecordCount": None,
                    "excludedRecordCount": None, "totalUnits": None, "missingRegionRows": None,
                    "intercoRows": None, "unclassifiedCategoryRows": None, "notes": [reason]},
        "availability": {name: {"status": "NOT_READY", "reason": reason} for name in ["monthly", "regions", "products"]},
        "sources": [{"name": f"Sales_MODEL_READY_{year}.xlsx", "periodFrom": None, "periodTo": None,
                     "sourceRecordCount": None, "eligibleRecordCount": None}
                    for year in range(SUPPORTED_FROM.year, SUPPORTED_TO.year + 1)],
    }
