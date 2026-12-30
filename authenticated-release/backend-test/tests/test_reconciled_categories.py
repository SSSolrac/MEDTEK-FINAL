import csv
import hashlib
import io
import json

import pytest

from api.review_mappings import reconciled_categories
from ops.build_reconciled_categories import reconcile


def encoded(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["Product_ID", "Category", "Status", "Basis", "Sales_Labels", "Master_Labels"])
    writer.writerows(rows)
    return stream.getvalue().encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def test_reconciliation_preserves_provenance_and_never_approves():
    raw = encoded([("A", "Devices", "Provisional", "Master matches one conflicting sales label",
                    json.dumps(["Devices", "Other"]), json.dumps(["Devices"])),
                   ("B", "Unclassified", "Unclassified", "No source label", "[]", "[]")])
    result = reconciled_categories(raw, digest(raw), {"A": {}, "B": {}})
    assert result["A"]["status"] == "Provisional"
    assert result["A"]["salesLabels"] == ["Devices", "Other"]
    assert result["A"]["masterLabels"] == ["Devices"]
    assert result["B"]["group"] == "Unclassified"
    with pytest.raises(ValueError):
        reconciled_categories(raw, "0" * 64, {"A": {}, "B": {}})
    with pytest.raises(ValueError):
        reconciled_categories(raw, digest(raw), {"A": {}})


def test_reconciliation_rejects_approval_and_duplicate_skus():
    row = ("A", "Devices", "Verified", "Master and sales agree", '["Devices"]', '["Devices"]')
    raw = encoded([row])
    with pytest.raises(ValueError):
        reconciled_categories(raw, digest(raw), {"A": {}})


def test_reconcile_keeps_disagreements_and_missing_sources_visible():
    sales = {
        "A": {"Category": "Conflicting", "Status": "Conflicting", "Source_Labels": '["Devices", "Other"]'},
        "B": {"Category": "Unclassified", "Status": "Unclassified", "Source_Labels": '[]'},
        "C": {"Category": "Devices", "Status": "Provisional", "Source_Labels": '["Devices"]'},
        "D": {"Category": "Unclassified", "Status": "Unclassified", "Source_Labels": '[]'},
    }
    rows = {r[0]: r for r in reconcile(sales, {"A": ["Devices"], "B": ["Other"], "C": ["Other"]})}
    assert rows["A"][1:4] == ("Devices", "Provisional", "Master matches one conflicting sales label")
    assert rows["B"][1:4] == ("Other", "Provisional", "Product master only")
    assert rows["C"][1:4] == ("Conflicting", "Conflicting", "Master and sales disagree")
    assert rows["D"][1:4] == ("Unclassified", "Unclassified", "No source label")
    raw = encoded([("A", "Devices", "Provisional", "Sales records only", '["Devices"]', '[]')] * 2)
    with pytest.raises(ValueError):
        reconciled_categories(raw, digest(raw), {"A": {}})
