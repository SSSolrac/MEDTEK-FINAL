"""Read-only projections of the hash-pinned COSTED476 input archive."""
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
import math
import mmap
import re

from verified_advisory_summary import SOURCE


def records(blob, name):
    # Only decode selected tables. The full shipment ledger exceeds 400 MB.
    key = ('"' + name + '":{"columns":').encode()
    start = blob.find(key)
    if start < 0:
        raise ValueError("Missing archived table")
    end = blob.find(b']},"', start)
    if end < 0 or end - start > 5_000_000:
        raise ValueError("Unexpected table boundary")
    return json.loads(blob[start + len(name) + 3:end + 2])["records"]


def shipment_sizes(blob):
    start = blob.find(b'"prospective_shipments":{"columns":')
    end = blob.find(b']},"', start)
    if start < 0 or end < 0:
        raise ValueError("Missing shipment ledger")
    pattern = re.compile(rb'"Chargeable_Quantity":([0-9.eE+-]+),"Chargeable_Quantity_Basis":"([^"]+)",'
                         rb'"Chargeable_Unit":"([^"]+)","Component":"([^"]+)"')
    groups = {}
    for match in pattern.finditer(blob, start, end):
        amount, basis, unit, component = match.groups()
        value = float(amount)
        if not math.isfinite(value) or value < 0:
            raise ValueError("Invalid shipment quantity")
        key = (component.decode(), basis.decode(), unit.decode())
        count, low, high = groups.get(key, (0, value, value))
        groups[key] = count + 1, min(low, value), max(high, value)
    if sum(row[0] for row in groups.values()) != 309434:
        raise ValueError("Incomplete shipment ledger")
    return groups


@lru_cache(maxsize=1)
def project(path, identity):
    # Cache by the same file identity checked by the authenticated advisory route.
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as blob:
        if hashlib.sha256(blob).hexdigest() != SOURCE["artifact_sha256"]:
            raise ValueError("Input archive mismatch")
        mappings = records(blob, "hub_region_map")
        policy = records(blob, "serving_policy")
        lanes = records(blob, "lanes")
        rules = records(blob, "client_lead_time_rules")
        resources = records(blob, "resource_summary")
        tariffs = records(blob, "prospective_tariffs")
        holding = records(blob, "prospective_holding_rates")
        sizes = shipment_sizes(blob)

    rows = []

    def add(table, kind, item, value, unit):
        rows.append(dict(table=table, kind=kind, item=item, value=value, unit=unit))

    shares = defaultdict(float)
    for row in mappings:
        if not row["Active_Flag"]:
            continue
        key = row["Scenario"], row["Region"]
        shares[key] += row["Allocation_Share"]
        add("hub_region_map", "Configured", " / ".join((*key, row["Primary_Hub"])),
            row["Allocation_Share"] * 100, "% of regional allocation before fallback")
    if len(shares) != 14 or any(abs(x - 1) > 1e-9 for x in shares.values()):
        raise ValueError("Incomplete primary allocation")
    for row in lanes:
        add("lanes", "Modeled", "Supplier to " + row["Receiving_Hub"],
            row["Total_Inbound_Lead_Time_Days"], "days inclusive")
    for row in rules:
        if row["Movement_Class"].endswith("_TO_CUSTOMER"):
            add("client_lead_time_rules", "Client-provided range",
                row["Movement_Class"] + " / " + row["Transport_Mode"],
                f'{row["Min_Lead_Time_Days"]:g} to {row["Max_Lead_Time_Days"]:g}',
                "days / " + row["Distribution"])
    for status, count in Counter(row["Policy_Status"] for row in policy).items():
        add("serving_policy", "Configured", status, count, "SKU-hub policy rows")
    for row in resources:
        add("resource_summary", "Modeled capacity", row["Scenario"] + " / " + row["Hub_ID"],
            row["Available_Time"], "available " + row["Time_Unit"].lower())
    for (component, basis, unit), (count, low, high) in sizes.items():
        add("prospective_shipments", "Modeled charges", component + " / " + basis,
            count, "shipment lines")
        add("prospective_shipments", "Modeled charges", component + " / " + basis,
            f"{low} to {high}", unit + " chargeable per line")
    for basis, count in Counter(row["Rate_Unit"] for row in tariffs).items():
        add("prospective_tariffs", "Research assumption", basis, count, "PHP tariff rows")
    for row in holding:
        add("prospective_holding_rates", "Research assumption", row["Scenario"],
            row["Value"] * 100, "% per year")
    return dict(advisory=SOURCE["advisory_id"], artifact=SOURCE["artifact_sha256"],
                inputs=SOURCE["input_tables_sha256"], rows=rows)
