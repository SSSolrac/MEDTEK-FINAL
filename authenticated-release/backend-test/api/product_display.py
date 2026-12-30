"""Display-only product names. SKU keys and forecast values are never rewritten."""
import csv
import io
from functools import lru_cache


@lru_cache(maxsize=2)
def parse_product_display(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if reader.fieldnames != ["Product_ID", "Display_Name", "Name_Status"]:
        raise ValueError("Invalid product display schema")
    result = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Incomplete product display record")
        sku, name, status = (row[k] for k in reader.fieldnames)
        if (not sku or sku != sku.strip() or sku in result
                or status not in {"Source name", "Conflicting names", "No source name"}
                or (status == "Source name") != bool(name)
                or len(name) > 500 or any(ord(c) < 32 for c in name)):
            raise ValueError("Invalid product display record")
        result[sku] = {"name": name or None, "status": status}
    if not result:
        raise ValueError("Empty product display mapping")
    return result


def product_display_for(raw, products):
    mapping = parse_product_display(raw)
    if mapping.keys() != products.keys():
        raise ValueError("Product display cohort mismatch")
    return mapping
