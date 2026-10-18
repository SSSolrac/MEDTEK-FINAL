"""Document evidence schema; categories describe documents, not shipment purpose."""
from __future__ import annotations

import re

import pandas as pd


DOCUMENT_COUNT_COLUMNS = {
    "SALES_ONLY": "Sales_Only_Record_Count",
    "TRANSFER_ONLY": "Transfer_Only_Record_Count",
    "MIXED_SALES_TRANSFER": "Mixed_Document_Record_Count",
    "OTHER_OR_UNCLASSIFIED": "Other_Unclassified_Record_Count",
}
PROVENANCE_COLUMNS = (
    *DOCUMENT_COUNT_COLUMNS.values(),
    "Sales_Only_Median_Billing_Amount",
    "Customer_Delivery_Evidence_Review_Status",
)


def classify_document_type(value: object) -> str:
    """Recognize sales/transfer document descriptions, including observed typos.

    Match whole words so unrelated text does not become sales evidence. Unknown
    descriptions remain unclassified; no shipment purpose is inferred.
    """
    if pd.isna(value):
        return "OTHER_OR_UNCLASSIFIED"
    text = re.sub(r"[^A-Z0-9]+", " ", str(value).upper()).strip()
    text = re.sub(r"\bINVIOCES?\b", "INVOICE", text)
    text = re.sub(r"\bTRANFER\b", "TRANSFER", text)
    sales = bool(re.search(r"\bSALES?\s+(?:INVOICES?|INV|ORDERS?)\b", text))
    transfer = bool(re.search(r"\bTRANSFERS?\b", text))
    if sales and transfer:
        return "MIXED_SALES_TRANSFER"
    if sales:
        return "SALES_ONLY"
    if transfer:
        return "TRANSFER_ONLY"
    return "OTHER_OR_UNCLASSIFIED"
