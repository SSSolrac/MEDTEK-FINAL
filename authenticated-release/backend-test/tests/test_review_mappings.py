import hashlib
from decimal import Decimal

import pytest

from api.review_mappings import categories, conversions, converted_total


def pinned(tmp_path, content):
    raw = content.encode()
    path = tmp_path / "mapping.csv"
    path.write_bytes(raw)
    return path, hashlib.sha256(raw).hexdigest()


def test_category_mapping_requires_known_unique_skus_and_pin(tmp_path):
    path, digest = pinned(tmp_path, "Product_ID,Category,Approval_Reference\nA,Tools,review-1\n")
    assert categories(path, digest, {"A": {}})["A"]["status"] == "Verified"
    with pytest.raises(ValueError):
        categories(path, "0" * 64, {"A": {}})
    with pytest.raises(ValueError):
        categories(path, digest, {"B": {}})
    path, digest = pinned(tmp_path, "Product_ID,Category,Approval_Reference\nA,Tools,r1\nA,Other,r2\n")
    with pytest.raises(ValueError):
        categories(path, digest, {"A": {}})


@pytest.mark.parametrize("factor", ["NaN", "Infinity", "-2", "0", "bad"])
def test_invalid_conversion_factors(tmp_path, factor):
    path, digest = pinned(tmp_path, f"Product_ID,Base_Unit,Target_Unit,Factor,Approval_Reference\nA,BOX,EA,{factor},r1\n")
    with pytest.raises(ValueError):
        conversions(path, digest, {"A": "BOX"})


def test_conversion_never_drops_unresolved_or_unmapped_skus(tmp_path):
    path, digest = pinned(tmp_path, "Product_ID,Base_Unit,Target_Unit,Factor,Approval_Reference\nA,BOX,EA,12,r1\n")
    units = {"A": "BOX", "B": "EA", "C": None, "D": "PACK"}
    factors = conversions(path, digest, units)
    assert converted_total({"A": "2", "B": "3"}, units, factors, "EA") == Decimal(27)
    assert converted_total({"A": "2", "C": "1"}, units, factors, "EA") is None
    assert converted_total({"A": "2", "D": "1"}, units, factors, "EA") is None
    assert converted_total({}, units, factors, "EA") is None
