"""Read-only local Demand Forecast context, tied to the verified Scenario A release."""
import csv
import hashlib
import io
import json
import os
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache

from fastapi import Depends, HTTPException, Request
from sqlalchemy import text

from api.active_forecast import FORECAST_SHA256, GEOGRAPHIC_REGIONS, evidence
from database.database import get_db

UNIT_SHA = "63d38c6ad939111076e02417f885c18300fc5c426603f56e2fdb44ac76e486e5"


def unit_mapping(raw, products):
    units = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        sku = row["Product_ID"]
        if sku in units or row["Source_Revised_Forecast_SHA256"] != FORECAST_SHA256:
            raise ValueError("Duplicate or unrelated unit evidence")
        codes = json.loads(row["Selected_2025_Base_UOMs"])
        confirmed = (len(codes) == 1 and codes[0] in json.loads(row["Simulation_UOMs"])
                     and row["Unique_Base_UOM_Master_Row"] == "True"
                     and row["Master_UOM_Or_Physical_Flag_Conflict"] == "False")
        units[sku] = codes[0] if confirmed else None
    if units.keys() != products.keys():
        raise ValueError("Unit evidence cohort mismatch")
    return units


def observed(db, cohort, region, comparable):
    # Only eligible 2025 invoice dates. The revised ISO-week scenarios are separate.
    query = """SELECT product_id, invoice_date, quantity_base FROM sales_fact
               WHERE forecast_eligible=1 AND invoice_date BETWEEN '2025-01-01' AND '2025-12-31'"""
    if region != "All Regions":
        query += " AND region=:region"
    totals = defaultdict(Decimal)
    seen = set()
    recorded = set()
    for sku, stamp, value in db.execute(text(query), {"region": region}):
        if sku not in cohort:
            continue
        day = date.fromisoformat(stamp)
        week = day - timedelta(days=(day.weekday() + 1) % 7)
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0:
            raise ValueError("Invalid sales observation")
        totals[week] += amount
        seen.add(sku)
        recorded.add((sku, week))
    start = date(2024, 12, 29)
    series = []
    gaps = []
    for index in range(53):
        week = start + timedelta(weeks=index)
        if week not in totals:
            gaps.append(week.isoformat())
        if comparable:
            series.append({"period": week.isoformat(),
                           "historical": float(totals[week]) if week in totals else None})
    return {"history": series, "recordedSkuWeeks": len(recorded), "observedProducts": len(seen), "missing": gaps}


def classify_sales(rows):
    """Preserve gaps and disagreements. A sales label is not a master-data approval."""
    by_sku = defaultdict(set)
    for sku, label in rows:
        by_sku[sku].add((label or "").strip() or "Unclassified")
    result = {}
    for sku, labels in by_sku.items():
        if len(labels) > 1:
            group = status = "Conflicting"
        elif "Unclassified" in labels:
            group = status = "Unclassified"
        else:
            group, status = next(iter(labels)), "Provisional"
        result[sku] = {"group": group, "status": status, "labels": sorted(labels)}
    return result


def private_bytes(token, pin):
    from supabase_private_evidence import read_verified_bytes

    try:
        return read_verified_bytes(token, pin[0], pin[1])
    except (RuntimeError, ValueError, OSError):
        raise HTTPException(503, "Verified private forecast reference unavailable.") from None


def private_provisional_bytes(token, pin, object_name="medtek-provisional-categories.csv"):
    from supabase_private_evidence import read_verified_bytes_at_path
    try:
        return read_verified_bytes_at_path(token, pin[0], pin[1], object_name)
    except (RuntimeError, ValueError, OSError):
        raise HTTPException(503, "Provisional category reference unavailable.") from None


def install_hosted_forecast_context(app):
    """Enable only when an authorized operator has provisioned the pinned references.

    Hosted Data Mart history has no SKU key, so it cannot be joined to the
    selected SKU cohort. No local sales database is opened on the server.
    """
    size = os.getenv("MEDTEK_FORECAST_UNIT_EVIDENCE_BYTES", "").strip()
    if not size:
        return False
    def valid_size(value):
        if not value.isdecimal() or not 0 < int(value) <= 4 * 1024 * 1024:
            raise ValueError("Invalid private forecast reference size")
        return int(value)

    def optional_pin(name):
        digest = os.getenv(name + "_SHA256", "").strip()
        length = os.getenv(name + "_BYTES", "").strip()
        if not digest and not length:
            return None
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid private forecast reference digest")
        return digest, valid_size(length)

    install_forecast_context(
        app, hosted=True, unit_pin=(UNIT_SHA, valid_size(size)),
        category_pin=optional_pin("MEDTEK_FORECAST_CATEGORY"),
        provisional_pin=optional_pin("MEDTEK_FORECAST_PROVISIONAL_CATEGORY"),
        reconciled_pin=optional_pin("MEDTEK_FORECAST_RECONCILED_CATEGORY"),
        conversion_pin=optional_pin("MEDTEK_FORECAST_CONVERSION"),
        observed_conversion_pin=optional_pin("MEDTEK_FORECAST_OBSERVED_CONVERSION"),
        display_pin=optional_pin("MEDTEK_PRODUCT_DISPLAY"),
    )
    return True


def install_forecast_context(app, path=None, *, hosted=False, unit_pin=None,
                             category_pin=None, provisional_pin=None, reconciled_pin=None, conversion_pin=None,
                             observed_conversion_pin=None, display_pin=None):
    app.state.local_forecast_context = True

    @lru_cache(maxsize=1)
    def local_categories():
        # The local engine opens the pinned, immutable sales database read-only.
        with app.state.db_engine.connect() as connection:
            catalog = classify_sales(connection.execute(text("""
                SELECT DISTINCT product_id, subcategory FROM sales_fact
                WHERE forecast_eligible = 1 AND invoice_date BETWEEN '2025-01-01' AND '2025-12-31'
            """)))
        path = os.getenv("MEDTEK_APPROVED_CATEGORY_PATH")
        if path:
            from api.review_mappings import categories as approved_categories
            try:
                catalog.update(approved_categories(path, os.environ["MEDTEK_APPROVED_CATEGORY_SHA256"], catalog))
            except (OSError, ValueError, KeyError):
                raise HTTPException(503, "Reviewed category mapping is unavailable or invalid.") from None
        return catalog

    def categories(token=None, products=None):
        if not hosted:
            return local_categories()
        from api.review_mappings import categories as approved_categories, provisional_categories, reconciled_categories
        try:
            if reconciled_pin:
                catalog = reconciled_categories(private_provisional_bytes(token, reconciled_pin, "medtek-reconciled-categories.csv"), reconciled_pin[0], products)
            elif provisional_pin:
                catalog = provisional_categories(private_provisional_bytes(token, provisional_pin), provisional_pin[0], products)
            else:
                catalog = {}
            if category_pin:
                catalog.update(approved_categories(private_bytes(token, category_pin), category_pin[0], products))
            return catalog
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Reviewed category mapping is unavailable or invalid.") from None

    app.state.forecast_categories = categories

    def trace_metadata(token, products):
        try:
            raw = private_bytes(token, unit_pin) if hosted else path.read_bytes()
            units = unit_mapping(raw, products)
            catalog = categories(token, products)
            display = product_display(token, products)
            return {sku: {"unit": units.get(sku), "category": catalog.get(sku, {}).get("group", "Unclassified"),
                          "categoryStatus": catalog.get(sku, {}).get("status", "Unclassified"),
                          **({"name": display[sku]["name"]} if sku in display else {})}
                    for sku in products}
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Forecast trace references are unavailable or invalid.") from None

    app.state.forecast_trace_metadata = trace_metadata

    def product_display(token, products):
        if not display_pin:
            return {}
        from api.product_display import product_display_for
        try:
            return product_display_for(private_bytes(token, display_pin), products)
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Product display reference is invalid.") from None

    app.state.forecast_product_display = product_display

    @app.get("/api/forecast-context")
    def context(request: Request, product: str, period: str, region: str, unit: str = "", category: str = "",
                target_unit: str = "", observed_target: str = "", db=Depends(get_db)):
        token = getattr(request.state, "medtek_storage_access_token", None)
        _, products, weeks, metrics, shares = evidence(token)
        if period != "2026" or region not in ("All Regions", *GEOGRAPHIC_REGIONS):
            raise HTTPException(400, "Unsupported forecast scope.")
        if product != "All Products" and product not in products:
            raise HTTPException(404, "Unknown product.")
        try:
            raw = private_bytes(token, unit_pin) if hosted else path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != UNIT_SHA:
                raise ValueError("Unit digest mismatch")
            units = unit_mapping(raw, products)
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Verified base-unit reference unavailable.") from None
        eligible = {sku for sku in products if region == "All Regions" or region in shares.get(sku, {})}
        catalog = categories(token, products)
        if category:
            eligible = {sku for sku in eligible if catalog.get(sku, {}).get("group", "Unclassified") == category}
            if not eligible:
                raise HTTPException(404, "No forecast in this region for the selected category.")
        counts = Counter(units[s] for s in eligible if units[s])
        single = product != "All Products"
        if single:
            if product not in eligible:
                raise HTTPException(404, "No verified allocation.")
            basis = units[product]
            cohort = {product}
        else:
            if not counts:
                raise HTTPException(400, "No confirmed unit for this selection. Choose an individual product.")
            if unit and unit not in counts:
                raise HTTPException(400, "No such base unit for this region.")
            basis = unit or counts.most_common(1)[0][0]
            cohort = {sku for sku in eligible if units[sku] == basis}
        totals = defaultdict(Decimal)
        national = Decimal(0)
        geographic = Decimal(0)
        for sku in sorted(cohort):
            allocated = sum(shares.get(sku, {}).values(), Decimal(0))
            share = Decimal(1) if region == "All Regions" else shares[sku][region]
            for row in products[sku]:
                quantity = Decimal(row["Forecast_Qty"])
                national += quantity
                geographic += quantity * allocated
                totals[row["Forecast_Week"]] += quantity * share
        if weeks != [(date(2026, 1, 4) + timedelta(weeks=i)).isoformat() for i in range(52)]:
            raise HTTPException(503, "Incomplete forecast calendar.")
        groups = sorted({catalog.get(s, {}).get("group", "Unclassified") for s in cohort})
        statuses = sorted({catalog.get(s, {}).get("status", "Unclassified") for s in cohort})
        conversion = None
        targets = set()
        conversion_path = conversion_pin if hosted else os.getenv("MEDTEK_APPROVED_CONVERSION_PATH")
        if conversion_path:
            from api.review_mappings import conversions, converted_total
            try:
                conversion_sha = conversion_pin[0] if hosted else os.environ["MEDTEK_APPROVED_CONVERSION_SHA256"]
                mapping = private_bytes(token, conversion_pin) if hosted else conversion_path
                factors = conversions(mapping, conversion_sha, units)
                targets = {target for _, target in factors}
                if target_unit:
                    if target_unit not in targets:
                        raise ValueError("Unknown conversion target")
                    # Conversion covers the full filtered portfolio, including
                    # other base units. Never silently omit unresolved SKUs.
                    scope = {product} if single else eligible
                    quantities = {}
                    for sku in scope:
                        share = Decimal(1) if region == "All Regions" else shares[sku][region]
                        quantities[sku] = sum((Decimal(row["Forecast_Qty"]) * share
                                               for row in products[sku]), Decimal(0))
                    total = converted_total(quantities, units, factors, target_unit)
                    conversion = {"target": target_unit, "total": str(total) if total is not None else None,
                                  "products": len(scope),
                                  "sha256": conversion_sha}
            except (OSError, ValueError, KeyError):
                raise HTTPException(503, "Reviewed conversion mapping is unavailable or invalid.") from None
        elif target_unit:
            raise HTTPException(400, "No reviewed conversion mapping is configured.")
        observed_targets, preview = [], None
        observed_path = observed_conversion_pin if hosted else os.getenv("MEDTEK_OBSERVED_CONVERSION_PATH")
        if observed_path:
            from api.review_mappings import observed_conversions, observed_preview
            try:
                if hosted:
                    from supabase_private_evidence import read_verified_bytes_at_path
                    observed_sha = observed_conversion_pin[0]
                    raw = read_verified_bytes_at_path(token, *observed_conversion_pin, "medtek-observed-conversions.csv")
                else:
                    observed_sha = os.environ["MEDTEK_OBSERVED_CONVERSION_SHA256"]
                    from pathlib import Path
                    raw = Path(observed_path).read_bytes()
                candidates = observed_conversions(raw, observed_sha, units)
                observed_targets = sorted({target for (sku, target) in candidates if sku in cohort})
                if observed_target:
                    if observed_target not in observed_targets:
                        raise HTTPException(400, "No observed candidates for this selection and target.")
                    quantities = {sku: sum((Decimal(row["Forecast_Qty"]) for row in products[sku]), Decimal(0))
                                  * (Decimal(1) if region == "All Regions" else shares[sku][region]) for sku in cohort}
                    preview = {**observed_preview(quantities, units, candidates, observed_target), "sha256": observed_sha}
            except (OSError, ValueError, KeyError, RuntimeError):
                raise HTTPException(503, "Observed conversion reference is unavailable or invalid.") from None
        elif observed_target:
            raise HTTPException(400, "No observed conversion reference is configured.")
        return {
            "categoryGroups": groups, "categoryStatuses": statuses,
            "categoryFilter": category, "categorySource": (
                ("2025 sales and product-master subcategories, provisional; reviewed SKU mappings where available" if reconciled_pin else
                 "2025 eligible sales records, provisional; reviewed SKU mappings where available" if provisional_pin else
                 "Reviewed SKU mapping; other SKUs unclassified" if category_pin else "No reviewed SKU mapping configured")
                if hosted else ("Reviewed mapping where available; otherwise 2025 eligible sales records"
                if os.getenv("MEDTEK_APPROVED_CATEGORY_PATH") else "2025 eligible sales records")),
            "conversionTargets": sorted(targets), "conversion": conversion,
            "observedConversionTargets": observed_targets, "observedConversionPreview": preview,
            "selectionReason": metrics[product]["Selection_Reason"] if single else None,
            "coverage": float(100 * geographic / national) if national else None,
            "unallocated": float(max(Decimal(0), national - geographic)),
            "unit": basis, "units": dict(counts.most_common()), "unitHash": UNIT_SHA,
            "unresolved": len(eligible) - sum(counts.values()), "eligible": len(eligible),
            "members": sorted(cohort), "products": len(cohort), "total": float(sum(totals.values())),
            "series": [{"period": week, "forecast": float(totals[week])} for week in weeks],
            "missingMape": sum(not m["ES_MAPE"] and not m["SARIMA_MAPE"] for m in metrics.values()),
            "folds": int(metrics[product]["Backtest_Folds"]) if single else None,
            "observations": int(metrics[product]["Backtest_Observations"]) if single else None,
            **({"history": [], "observedProducts": 0, "recordedSkuWeeks": 0, "missing": [],
                "historyAvailable": False,
                "historyReason": "Hosted Data Mart does not provide SKU-level history for this selection."}
               if hosted else {**observed(db, cohort, region, bool(basis)), "historyAvailable": True}),
        }
