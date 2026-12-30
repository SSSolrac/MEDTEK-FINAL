"""Build a private provisional SKU category reference from pinned sales evidence.

The output contains only SKU, category, status and source labels. It is never
an owner-approved mapping. Keep the output outside the repository.
"""
import argparse
import csv
import hashlib
import json
import sqlite3
from pathlib import Path

SALES_SHA = "f1e61672364cc11e34bf46ee8afc22a295afcb1d7af03cee21c96051b4cd12a0"
FORECAST_SHA = "985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9"


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sales", type=Path, required=True)
    parser.add_argument("--forecast", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if digest(args.sales) != SALES_SHA or digest(args.forecast) != FORECAST_SHA:
        parser.error("Input does not match the reviewed evidence")
    with args.forecast.open(encoding="utf-8-sig", newline="") as stream:
        products = {row["Product_ID"] for row in csv.DictReader(stream)}
    db = sqlite3.connect(args.sales.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        from collections import defaultdict, Counter
        labels = defaultdict(set)
        for sku, value in db.execute("""SELECT DISTINCT product_id, subcategory FROM sales_fact
              WHERE forecast_eligible=1 AND invoice_date BETWEEN '2025-01-01' AND '2025-12-31'"""):
            if sku in products:
                labels[sku].add((value or "").strip() or "Unclassified")
    finally:
        db.close()
    counts = Counter()
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("Product_ID", "Category", "Status", "Source_Labels"))
        for sku in sorted(products):
            values = sorted(labels[sku])
            if len(values) > 1:
                category = status = "Conflicting"
            elif not values or values == ["Unclassified"]:
                category = status = "Unclassified"
            else:
                category, status = values[0], "Provisional"
            counts[status] += 1
            writer.writerow((sku, category, status, json.dumps(values, ensure_ascii=False)))
    print("Status counts:", dict(counts))
    print("SHA256:", digest(args.output), "bytes:", args.output.stat().st_size)


if __name__ == "__main__":
    main()
