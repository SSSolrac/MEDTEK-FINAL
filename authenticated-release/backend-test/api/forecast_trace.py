"""Trace a displayed quantity to individual saved forecast SKU periods.

No cross-SKU totals are inferred. Month/year buckets follow the saved
week-start convention and regional quantities use the pinned allocation share.
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


def trace_candidates(products, shares, *, product, region, year, view, quantity,
                     precision=0, limit=100, allowed_products=None):
    if view not in {"weekly", "monthly", "annual"} or not 0 <= precision <= 3:
        raise ValueError("Unsupported trace view or precision")
    if not isinstance(quantity, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,6})?", quantity):
        raise ValueError("Enter a nonnegative decimal quantity")
    target = Decimal(quantity)
    step = Decimal(1).scaleb(-precision)
    if target.quantize(step, rounding=ROUND_HALF_UP) != target:
        raise ValueError("Quantity has more decimal places than the selected precision")
    if not 1 <= limit <= 100:
        raise ValueError("Invalid trace result limit")
    if product != "All Products" and product not in products:
        raise ValueError("Unknown product")
    results = []
    for sku, rows in products.items():
        if product != "All Products" and sku != product:
            continue
        if allowed_products is not None and sku not in allowed_products:
            continue
        if region == "All Regions":
            share = Decimal(1)
        elif region in shares.get(sku, {}):
            share = shares[sku][region]
        else:
            continue
        buckets = defaultdict(list)
        for row in rows:
            week = row["Forecast_Week"]
            if not week.startswith(year + "-"):
                continue
            key = week if view == "weekly" else week[:7] if view == "monthly" else year
            buckets[key].append(row)
        for key, records in buckets.items():
            source = sum((Decimal(row["Forecast_Qty"]) for row in records), Decimal(0))
            amount = source * share
            if not amount.is_finite() or amount < 0:
                raise ValueError("Invalid saved forecast quantity")
            if amount.quantize(step, rounding=ROUND_HALF_UP) != target:
                continue
            results.append({
                "product": sku, "period": key, "sourceQuantity": str(source),
                "quantity": str(amount), "regionalShare": str(share),
                "exact": amount == target, "sourceWeeks": len(records),
                "firstWeek": min(row["Forecast_Week"] for row in records),
                "lastWeek": max(row["Forecast_Week"] for row in records),
                "finalModel": records[0]["Final_Model_Used"],
            })
    results.sort(key=lambda item: (not item["exact"], abs(Decimal(item["quantity"]) - target),
                                   item["product"], item["period"]))
    return {"matches": results[:limit], "matchCount": len(results),
            "truncated": len(results) > limit, "quantity": quantity,
            "precision": precision, "view": view, "scope": {
                "product": product, "region": region, "year": year},
            "rounding": "half-up", "grouping": "week-start",
            "scopeNote": "Individual SKU periods only; original screenshot identity is not established."}
