"""Reconcile existing sales and product-master labels without approving categories.

Writes only SKU, category and provenance fields to a private output file.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

MASTER_SHA = "f212d3597f04e39bd2159305a09e98a3a55c59fe6a189ed7ce0b7d1cb728423b"
SALES_SHA = "3b00b527950958a4dd4d246668eae8e567cafe1e55fbdb2d7450b313c8480723"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reconcile(sales, master):
    def norm(value):
        return " ".join(str(value).split()).casefold()
    result = []
    for sku, row in sorted(sales.items()):
        labels = json.loads(row["Source_Labels"])
        candidates = {norm(x): x for x in master.get(sku, []) if norm(x)}
        actual = {norm(x): x for x in labels if norm(x) != "unclassified"}
        if len(candidates) > 1:
            category, status, basis = "Conflicting", "Conflicting", "Conflicting master labels"
        elif len(candidates) == 1 and not actual:
            category, status, basis = next(iter(candidates.values())), "Provisional", "Product master only"
        elif len(candidates) == 1 and next(iter(candidates)) in actual:
            category = actual[next(iter(candidates))]
            status = "Provisional"
            basis = "Master matches one conflicting sales label" if len(labels) > 1 else "Master and sales agree"
        elif len(candidates) == 1:
            category, status, basis = "Conflicting", "Conflicting", "Master and sales disagree"
        else:
            category, status, basis = row["Category"], row["Status"], "Sales records only" if actual else "No source label"
        result.append((sku, category, status, basis, json.dumps(labels, ensure_ascii=False),
                       json.dumps(sorted(candidates.values()), ensure_ascii=False)))
    return result


def main():
    from openpyxl import load_workbook
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("master", "sales", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if digest(args.master) != MASTER_SHA or digest(args.sales) != SALES_SHA:
        parser.error("Source identity does not match the reviewed inputs")
    with args.sales.open(encoding="utf-8-sig", newline="") as stream:
        sales = {r["Product_ID"]: r for r in csv.DictReader(stream)}
    master = defaultdict(list)
    workbook = load_workbook(args.master, read_only=True, data_only=True)
    try:
        rows = workbook["PRODUCT_MASTER_MODEL_READY"].values
        headers = list(next(rows))
        key, sub = headers.index("New Product Id"), headers.index("Subcategory")
        for row in rows:
            sku = str(row[key] or "").strip()
            if sku in sales and row[sub] is not None:
                master[sku].append(" ".join(str(row[sub]).split()))
    finally:
        workbook.close()
    result = reconcile(sales, master)
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("Product_ID", "Category", "Status", "Basis", "Sales_Labels", "Master_Labels"))
        writer.writerows(result)
    print("Status counts:", dict(Counter(row[2] for row in result)))
    print("SHA256:", digest(args.output), "bytes:", args.output.stat().st_size)


if __name__ == "__main__":
    main()
