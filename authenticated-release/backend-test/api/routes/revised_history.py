"""Read-only annual summaries for the separately modeled sales history scenario."""

import csv
import hashlib
import io
import os
import stat
from copy import deepcopy
from datetime import date, timedelta
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request


router = APIRouter(prefix="/api", tags=["Revised Historical Scenario"])
DEFAULT_SOURCE_FILE = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "scenarios"
    / "revised_sales"
    / "Sales_SKU_Week_Scenarios.csv"
)
SOURCE_FILE = Path(os.getenv("MEDTEK_REVISED_HISTORY_SOURCE", str(DEFAULT_SOURCE_FILE))).expanduser()
EXPECTED_SOURCE_SIZE = 1_160_481
EXPECTED_SOURCE_SHA256 = "13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738"
REQUIRED_COLUMNS = {
    "Scenario_year",
    "Existing_2025_SKU",
    "ISO_week",
    "Eligible_source_base_quantity",
}
SCENARIO_YEARS = {2021, 2022, 2023, 2024}


def _read_source(path: Path, expected_size: int | None, expected_sha256: str | None) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Revised historical scenario source is unavailable.")
            payload = source.read((expected_size + 1) if expected_size is not None else -1)
            after = os.fstat(source.fileno())
        current = os.stat(path, follow_symlinks=False)
    except OSError:
        raise ValueError("Revised historical scenario source is unavailable.") from None
    identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
    if (
        not stat.S_ISREG(current.st_mode)
        or identity(before) != identity(after)
        or identity(before) != identity(current)
        or Path(path).is_symlink()
    ):
        raise ValueError("Revised historical scenario source changed during verification.")
    if expected_size is not None and len(payload) != expected_size:
        raise ValueError("Revised historical scenario source integrity verification failed.")
    if expected_sha256 is not None and hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ValueError("Revised historical scenario source integrity verification failed.")
    return payload


def build_revised_history(
    path: Path = SOURCE_FILE,
    *,
    expected_size: int | None = None,
    expected_sha256: str | None = None,
) -> dict:
    """Aggregate the supplied weekly scenario records without deriving dates or regions."""
    if not path.is_file():
        raise ValueError("Revised historical scenario source file is unavailable.")
    payload = _read_source(path, expected_size, expected_sha256)
    return _build_revised_history_payload(payload, path.name)


def build_revised_history_from_bytes(
    payload: bytes,
    *,
    source_name: str,
    expected_size: int,
    expected_sha256: str,
) -> dict:
    """Aggregate bytes fetched from private storage after exact pin verification."""
    if (
        not isinstance(payload, bytes)
        or len(payload) != expected_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise ValueError("Revised historical scenario source integrity verification failed.")
    return _build_revised_history_payload(payload, source_name)


def _build_revised_history_payload(payload: bytes, source_name: str) -> dict:
    # The caller has already checked the evidence size and SHA-256. Key the
    # cached aggregation by the complete immutable payload and source label so
    # a new evidence version cannot reuse old totals. Keep just one version;
    # return a copy so response handling or callers cannot mutate the cache.
    return deepcopy(_cached_revised_history_payload(payload, source_name))


@lru_cache(maxsize=1)
def _cached_revised_history_payload(payload: bytes, source_name: str) -> dict:

    totals = defaultdict(Decimal)
    products = defaultdict(set)
    weeks = defaultdict(set)
    records = defaultdict(int)
    monthly = defaultdict(lambda: defaultdict(Decimal))

    try:
        with io.TextIOWrapper(io.BytesIO(payload), encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
                raise ValueError("Revised historical scenario source schema is incomplete.")

            for line_number, row in enumerate(reader, start=2):
                try:
                    year = int(row["Scenario_year"])
                    week = int(row["ISO_week"])
                    product = row["Existing_2025_SKU"].strip()
                    quantity = Decimal(row["Eligible_source_base_quantity"])
                except (AttributeError, TypeError, ValueError, InvalidOperation):
                    raise ValueError(
                        f"Revised historical scenario row {line_number} is invalid."
                    ) from None

                if year not in SCENARIO_YEARS or not 1 <= week <= 53 or not product:
                    raise ValueError(
                        f"Revised historical scenario row {line_number} has an invalid year, week, or product."
                    )
                if not quantity.is_finite() or quantity < 0:
                    raise ValueError(
                        f"Revised historical scenario row {line_number} has an invalid quantity."
                    )

                totals[year] += quantity
                products[year].add(product)
                weeks[year].add(week)
                records[year] += 1

                # Model month totals by spreading each ISO-week quantity evenly
                # across its calendar days inside Scenario_year. This preserves
                # each annual total while clearly remaining a modeled allocation.
                try:
                    week_start = date.fromisocalendar(year, week, 1)
                except ValueError:
                    # The source includes a Week 53 bucket for years without an
                    # ISO Week 53. Keep its quantity inside the scenario year.
                    week_start = date(year, 12, 25)
                days_by_month = defaultdict(int)
                for day_offset in range(7):
                    day = week_start + timedelta(days=day_offset)
                    if day.year == year:
                        days_by_month[day.month] += 1
                modeled_days = sum(days_by_month.values())
                if modeled_days:
                    for month, days in days_by_month.items():
                        monthly[year][month] += quantity * days / modeled_days
    except OSError:
        raise ValueError("Revised historical scenario source file cannot be read.") from None

    if set(totals) != SCENARIO_YEARS:
        raise ValueError("Revised historical scenario must include each year from 2021 through 2024.")

    return {
        "scenario": "REVISED_2025_BASED_SCENARIO",
        "source_file": source_name,
        "quantity_basis": "Eligible base-UOM quantity; units may differ by product.",
        "years": [
            {
                "year": year,
                "quantity": float(totals[year]),
                "record_count": records[year],
                "product_count": len(products[year]),
                "week_count": len(weeks[year]),
                "months": [
                    {
                        "month": month,
                        "quantity": float(monthly[year][month]),
                        "evidence_status": "MODELED_ISO_WEEK_CALENDAR_DAY_ALLOCATION",
                    }
                    for month in range(1, 13)
                ],
                "evidence_status": "MODELED_SCENARIO_NOT_OBSERVED_HISTORY",
            }
            for year in sorted(SCENARIO_YEARS)
        ],
        "limitations": [
            "2021–2024 are modeled scenarios derived from 2025-based inputs, not observed historical sales.",
            "Modeled monthly values allocate each ISO-week total evenly across its calendar days within the scenario year; they are not observed invoice-month totals.",
            "A source Week 53 that has no ISO calendar equivalent is allocated to December 25–31 for the modeled monthly view.",
            "No invoice dates, regional allocations, or observed historical sales are inferred.",
            "The unchanged 2025 reference is supplied separately from the original historical Data Mart.",
        ],
    }


@router.get("/analytics/revised-scenario")
def revised_historical_scenario(request: Request):
    try:
        if os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower() == "supabase":
            # Imported only in the authenticated serverless deployment. Local
            # previews continue to use their pinned read-only source file.
            from supabase_private_evidence import (
                PrivateEvidenceError,
                read_verified_bytes,
            )

            try:
                payload = read_verified_bytes(
                    getattr(request.state, "medtek_storage_access_token", None),
                    EXPECTED_SOURCE_SHA256,
                    EXPECTED_SOURCE_SIZE,
                )
            except PrivateEvidenceError:
                raise HTTPException(
                    503,
                    detail="Revised historical scenario evidence is unavailable.",
                ) from None
            return build_revised_history_from_bytes(
                payload,
                source_name=SOURCE_FILE.name,
                expected_size=EXPECTED_SOURCE_SIZE,
                expected_sha256=EXPECTED_SOURCE_SHA256,
            )
        return build_revised_history(
            SOURCE_FILE,
            expected_size=EXPECTED_SOURCE_SIZE,
            expected_sha256=EXPECTED_SOURCE_SHA256,
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
