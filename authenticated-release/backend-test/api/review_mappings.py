"""Read-only, explicitly pinned owner mappings for local forecast review.

The pin identifies a reviewed file. It does not establish that approval was
granted. The owner must verify the approval reference before configuring it.
"""
import csv
import hashlib
import io
import json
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


def provisional_categories(path, digest, products):
    """Read source labels without promoting them to owner-approved categories."""
    result = {}
    for row in pinned_rows_allow_empty_labels(path, digest):
        sku, category, status = row["Product_ID"], row["Category"], row["Status"]
        try:
            labels = json.loads(row["Source_Labels"])
        except (ValueError, TypeError):
            raise ValueError("Invalid category source labels") from None
        if (sku not in products or sku in result or not isinstance(labels, list)
                or any(not isinstance(label, str) or not label.strip() for label in labels)
                or len(set(labels)) != len(labels)):
            raise ValueError("Invalid provisional category row")
        if status == "Provisional":
            valid = len(labels) == 1 and labels[0] != "Unclassified" and category == labels[0]
        elif status == "Conflicting":
            valid = len(labels) > 1 and category == "Conflicting"
        elif status == "Unclassified":
            valid = labels in ([], ["Unclassified"]) and category == "Unclassified"
        else:
            valid = False
        if not valid:
            raise ValueError("Inconsistent provisional category status")
        result[sku] = {"group": category, "status": status, "labels": labels}
    if result.keys() != products.keys():
        raise ValueError("Provisional category cohort mismatch")
    return result


def pinned_rows_allow_empty_labels(path, digest):
    raw = path if isinstance(path, bytes) else Path(path).read_bytes()
    if len(raw) > 4 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Category reference checksum mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    columns = {"Product_ID", "Category", "Status", "Source_Labels"}
    if reader.fieldnames is None or len(reader.fieldnames) != len(columns) or set(reader.fieldnames) != columns:
        raise ValueError("Unexpected category reference columns")
    rows = list(reader)
    if not rows or any(None in row or any(not isinstance(v, str) or not v.strip() for v in row.values()) for row in rows):
        raise ValueError("Incomplete category reference")
    return [{key: value.strip() for key, value in row.items()} for row in rows]


def reconciled_categories(raw, digest, products):
    """Validate a source reconciliation while preserving unapproved provenance."""
    if not isinstance(raw, bytes) or len(raw) > 4 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Reconciled category checksum mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    columns = ["Product_ID", "Category", "Status", "Basis", "Sales_Labels", "Master_Labels"]
    if reader.fieldnames != columns:
        raise ValueError("Unexpected reconciliation schema")
    result = {}
    for row in reader:
        if None in row or any(not isinstance(v, str) or not v.strip() for v in row.values()):
            raise ValueError("Incomplete reconciliation row")
        sku, category, status, basis = (row[k].strip() for k in columns[:4])
        sales, master = (json.loads(row[k]) for k in columns[4:])
        if (sku not in products or sku in result or status not in {"Provisional", "Conflicting", "Unclassified"}
                or not isinstance(sales, list) or not isinstance(master, list)
                or any(not isinstance(x, str) or not x.strip() for x in sales + master)
                or (status == "Conflicting" and category != "Conflicting")
                or (status == "Unclassified" and category != "Unclassified")
                or (status == "Provisional" and category in {"Conflicting", "Unclassified"})):
            raise ValueError("Invalid reconciled category")
        labels = [category] if status == "Provisional" else sorted(set(sales + master))
        result[sku] = {"group": category, "status": status, "labels": labels, "basis": basis,
                       "salesLabels": sales, "masterLabels": master}
    if result.keys() != products.keys():
        raise ValueError("Reconciled category cohort mismatch")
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


def observed_conversions(raw, digest, units):
    """Parse invoice-derived candidates for research previews only."""
    if not isinstance(raw, bytes) or len(raw) > 1024 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Observed conversion checksum mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    columns = ["Product_ID", "Base_Unit", "Transaction_Unit", "Observed_Base_Per_Transaction_Unit",
               "Distinct_Invoice_Count", "Status", "Sales_SHA256", "Units_SHA256"]
    if reader.fieldnames != columns:
        raise ValueError("Unexpected observed conversion schema")
    result = {}
    for row in reader:
        if None in row or any(not isinstance(v, str) or not v.strip() for v in row.values()):
            raise ValueError("Incomplete observed conversion")
        sku, base, target = (row[k].strip() for k in columns[:3])
        try:
            factor = Decimal(row[columns[3]])
            count = int(row[columns[4]])
        except (InvalidOperation, ValueError):
            raise ValueError("Invalid observed conversion value") from None
        key = (sku, target)
        if (sku not in units or units[sku] != base or base == target or key in result
                or not factor.is_finite() or factor <= 0 or count < 2
                or row['Status'] != 'OBSERVED_NOT_APPROVED'
                or row['Sales_SHA256'] != '803ba38671a6b82581cb5788fc55583c6713a73cb5d42f92f4b55abe5242a257'
                or row['Units_SHA256'] != '63d38c6ad939111076e02417f885c18300fc5c426603f56e2fdb44ac76e486e5'):
            raise ValueError("Invalid observed conversion provenance")
        result[key] = (factor, count)
    if not result:
        raise ValueError("Empty observed conversion reference")
    return result


def observed_preview(quantities, units, candidates, target):
    """Return a labeled subtotal for covered SKUs, never an implied full total."""
    subtotal = Decimal(0)
    covered = 0
    for sku, quantity in quantities.items():
        base = units.get(sku)
        candidate = candidates.get((sku, target))
        if not base or (base != target and candidate is None):
            continue
        factor = Decimal(1) if base == target else candidate[0]
        subtotal += Decimal(quantity) / factor
        covered += 1
    return {"subtotal": str(subtotal) if covered else None, "covered": covered,
            "excluded": len(quantities) - covered, "products": len(quantities),
            "target": target, "status": "Exploratory, unapproved"}
