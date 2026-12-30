import hashlib
from decimal import Decimal

import pytest

from api.review_mappings import observed_conversions, observed_preview

HEADER = ('Product_ID,Base_Unit,Transaction_Unit,Observed_Base_Per_Transaction_Unit,'
          'Distinct_Invoice_Count,Status,Sales_SHA256,Units_SHA256\n')
SALES = '803ba38671a6b82581cb5788fc55583c6713a73cb5d42f92f4b55abe5242a257'
UNITS = '63d38c6ad939111076e02417f885c18300fc5c426603f56e2fdb44ac76e486e5'


def raw_rows(status='OBSERVED_NOT_APPROVED', count=2):
    return (HEADER + f'A,EA,BOX,10,{count},{status},{SALES},{UNITS}\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def test_observed_preview_keeps_uncovered_skus_out_of_subtotal():
    raw = raw_rows()
    units = {'A': 'EA', 'B': 'EA', 'C': None, 'D': 'BOX'}
    candidates = observed_conversions(raw, sha(raw), units)
    preview = observed_preview({'A': 50, 'B': 100, 'C': 2, 'D': 3}, units, candidates, 'BOX')
    assert Decimal(preview['subtotal']) == 8
    assert (preview['covered'], preview['excluded'], preview['products']) == (2, 2, 4)
    assert preview['status'] == 'Exploratory, unapproved'
    assert observed_preview({'B': 1}, units, candidates, 'BOX')['subtotal'] is None


@pytest.mark.parametrize('raw', [raw_rows(status='APPROVED'), raw_rows(count=1), raw_rows().replace(b',10,', b',NaN,')])
def test_rejects_invalid_or_misrepresented_candidates(raw):
    with pytest.raises(ValueError):
        observed_conversions(raw, sha(raw), {'A': 'EA'})


def test_rejects_wrong_hash_base_and_duplicates():
    raw = raw_rows()
    for data, digest, units in [(raw, '0' * 64, {'A': 'EA'}), (raw, sha(raw), {'A': 'ML'}),
                                (raw + raw.split(b'\n')[1] + b'\n', sha(raw + raw.split(b'\n')[1] + b'\n'), {'A': 'EA'})]:
        with pytest.raises(ValueError):
            observed_conversions(data, digest, units)
