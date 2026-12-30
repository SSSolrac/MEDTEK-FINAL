"""Build a private, name-only reference from the existing ProductMaster workbook.

Usage requires openpyxl. Keep the output outside the repository. No prices,
suppliers, or other workbook fields are copied. Names are never inferred.
"""
import argparse
import csv
import hashlib
from collections import defaultdict
from pathlib import Path

SOURCE_SHA256 = "f212d3597f04e39bd2159305a09e98a3a55c59fe6a189ed7ce0b7d1cb728423b"
FORECAST_SHA256 = "985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def display_rows(ids, records):
    names = defaultdict(set)
    for sku, value in records:
        if sku in ids and value is not None:
            name = " ".join(str(value).split())
            if name:
                names[sku].add(name)
    for sku in sorted(ids):
        values = names[sku]
        status = ("Source name" if len(values) == 1 else
                  "Conflicting names" if values else "No source name")
        yield sku, next(iter(values)) if len(values) == 1 else "", status


def main():
    from openpyxl import load_workbook

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--forecast", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if digest(args.source) != SOURCE_SHA256 or digest(args.forecast) != FORECAST_SHA256:
        parser.error("Input identity does not match the reviewed source and forecast")
    with args.forecast.open(encoding="utf-8-sig", newline="") as handle:
        ids = {row["Product_ID"] for row in csv.DictReader(handle)}
    workbook = load_workbook(args.source, read_only=True, data_only=True)
    try:
        rows = workbook["PRODUCT_MASTER_MODEL_READY"].values
        headers = list(next(rows))
        key, name = headers.index("New Product Id"), headers.index("Name_Clean")
        records = ((str(row[key]).strip() if row[key] is not None else "", row[name])
                   for row in rows)
        result = list(display_rows(ids, records))
    finally:
        workbook.close()
    # Exclusive creation avoids overwriting an existing private reference.
    with args.output.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("Product_ID", "Display_Name", "Name_Status"))
        writer.writerows(result)
    from collections import Counter
    print("Counts:", dict(Counter(row[2] for row in result)))
    print("SHA256:", digest(args.output), "bytes:", args.output.stat().st_size)


if __name__ == "__main__":
    main()
