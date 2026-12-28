"""Read-only local Demand Forecast context, tied to the verified Scenario A release."""
import csv
import hashlib
import io
import json
import os
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache

from fastapi import Depends, HTTPException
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


def install_forecast_context(app, path):
    app.state.local_forecast_context = True

    @lru_cache(maxsize=1)
    def categories():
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

    app.state.forecast_categories = categories

    @app.get("/api/forecast-context")
    def context(product: str, period: str, region: str, unit: str = "", category: str = "",
                target_unit: str = "", db=Depends(get_db)):
        _, products, weeks, metrics, shares = evidence()
        if period != "2026" or region not in ("All Regions", *GEOGRAPHIC_REGIONS):
            raise HTTPException(400, "Unsupported forecast scope.")
        if product != "All Products" and product not in products:
            raise HTTPException(404, "Unknown product.")
        try:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != UNIT_SHA:
                raise ValueError("Unit digest mismatch")
            units = unit_mapping(raw, products)
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Verified base-unit reference unavailable.") from None
        eligible = {sku for sku in products if region == "All Regions" or region in shares.get(sku, {})}
        catalog = categories()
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
        conversion_path = os.getenv("MEDTEK_APPROVED_CONVERSION_PATH")
        if conversion_path:
            from api.review_mappings import conversions, converted_total
            try:
                factors = conversions(conversion_path, os.environ["MEDTEK_APPROVED_CONVERSION_SHA256"], units)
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
                                  "sha256": os.environ["MEDTEK_APPROVED_CONVERSION_SHA256"]}
            except (OSError, ValueError, KeyError):
                raise HTTPException(503, "Reviewed conversion mapping is unavailable or invalid.") from None
        elif target_unit:
            raise HTTPException(400, "No reviewed conversion mapping is configured.")
        return {
            "categoryGroups": groups, "categoryStatuses": statuses,
            "categoryFilter": category, "categorySource": (
                "Reviewed mapping where available; otherwise 2025 eligible sales records"
                if os.getenv("MEDTEK_APPROVED_CATEGORY_PATH") else "2025 eligible sales records"),
            "conversionTargets": sorted(targets), "conversion": conversion,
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
            **observed(db, cohort, region, bool(basis)),
        }
