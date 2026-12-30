"""Read-only, explicitly pinned owner mappings for local forecast review.

The pin identifies a reviewed file. It does not establish that approval was
granted. The owner must verify the approval reference before configuring it.
"""
import csv
import hashlib
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path


def pinned_rows(path, digest, columns):
    raw = path if isinstance(path, bytes) else Path(path).read_bytes()
    if len(raw) > 4 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Mapping size or checksum does not match the reviewed pin")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if reader.fieldnames is None or len(reader.fieldnames) != len(columns) or set(reader.fieldnames) != set(columns):
        raise ValueError("Unexpected mapping columns")
    rows = list(reader)
    if not rows or any(None in row or any(not isinstance(v, str) or not v.strip()
                                          for v in row.values()) for row in rows):
        raise ValueError("Empty or incomplete mapping")
    return [{key: value.strip() for key, value in row.items()} for row in rows]


def categories(path, digest, products):
    result = {}
    for row in pinned_rows(path, digest, ("Product_ID", "Category", "Approval_Reference")):
        sku, label = row["Product_ID"], row["Category"]
        if sku not in products or sku in result or label.casefold() in {"unclassified", "conflicting"}:
            raise ValueError("Unknown, duplicate or invalid category mapping")
        result[sku] = {"group": label, "status": "Verified", "labels": [label],
                       "approvalReference": row["Approval_Reference"]}
    return result


def conversions(path, digest, units):
    """Return explicit SKU-specific factors. Missing factors remain unavailable."""
    result = {}
    columns = ("Product_ID", "Base_Unit", "Target_Unit", "Factor", "Approval_Reference")
    for row in pinned_rows(path, digest, columns):
        sku, base, target = row["Product_ID"], row["Base_Unit"], row["Target_Unit"]
        try:
            factor = Decimal(row["Factor"])
        except InvalidOperation:
            raise ValueError("Invalid conversion factor") from None
        key = (sku, target)
        if sku not in units or units[sku] != base or base == target or key in result or not factor.is_finite() or factor <= 0:
            raise ValueError("Unknown unit, duplicate or invalid conversion")
        result[key] = (factor, row["Approval_Reference"])
    return result


def converted_total(quantities, units, factors, target):
    """Convert only when every member has a known base and an explicit factor."""
    total = Decimal(0)
    for sku, quantity in quantities.items():
        base = units.get(sku)
        if not base:
            return None
        if base == target:
            factor = Decimal(1)
        elif (sku, target) in factors:
            factor = factors[sku, target][0]
        else:
            return None
        total += Decimal(quantity) * factor
    return total if quantities else None
