"""Pinned manifest for the private, precomputed advisory summary."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


SUMMARY_SCHEMA = "MEDTEK_CONDITIONAL_ADVISORY_SUMMARY_V1"
SUMMARY_GENERATED_AT = "2026-12-05T16:07:05Z"
SUMMARY_CALCULATION_VERSION = "CAPSTONE_V1"
SUMMARY_BYTES = 914
SUMMARY_SHA256 = "7d27106981f61688c00fa5f487b5a422cee98194c33bfd5538a948924aa0c975"
SUMMARY_OBJECT_PATH = (
    "sha256/42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9"
    "/summary/0000"
)

SOURCE = {
    "advisory_id": "ebf1bb35def7334298e2e95bebd39ea577a016d58998f193b0cca8bbc48016e1",
    "artifact_sha256": "42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9",
    "artifact_bytes": 577_592_908,
    "input_tables_sha256": "5535ab57b4e73e90dee82f19f08e7cd27497d65a97a8b70e8687717f7d202990",
    "forecast_sha256": "985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9",
    "forecast_bytes": 7_919_391,
    "full_response_sha256": "84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a",
}


class AdvisorySummaryError(ValueError):
    """A downloaded summary is invalid, stale, or not bound to the pinned source."""


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def validate_summary_bytes(payload: bytes) -> dict:
    """Validate bytes and source lineage before returning a summary projection."""
    if (
        not isinstance(payload, bytes)
        or len(payload) != SUMMARY_BYTES
        or hashlib.sha256(payload).hexdigest() != SUMMARY_SHA256
    ):
        raise AdvisorySummaryError("Pinned summary integrity verification failed.")
    try:
        envelope = json.loads(payload)
    except (ValueError, UnicodeDecodeError):
        raise AdvisorySummaryError("Pinned summary schema is invalid.") from None
    if not isinstance(envelope, dict):
        raise AdvisorySummaryError("Pinned summary schema is invalid.")
    if (
        envelope.get("schema") != SUMMARY_SCHEMA
        or envelope.get("generated_at_utc") != SUMMARY_GENERATED_AT
        or envelope.get("calculation_version") != SUMMARY_CALCULATION_VERSION
        or envelope.get("source") != SOURCE
    ):
        raise AdvisorySummaryError("Pinned summary lineage does not match active evidence.")

    summary = envelope.get("summary")
    if not isinstance(summary, dict) or set(summary) != {
        "official",
        "evaluation_status",
        "evaluation_scope",
        "official_approval_status",
        "products",
        "scenario_count",
        "final_recommendation",
    }:
        raise AdvisorySummaryError("Pinned summary fields are invalid.")
    if (
        summary.get("official") is not False
        or summary.get("evaluation_status") != "READY"
        or summary.get("evaluation_scope") != "RESEARCH_SCENARIO_ONLY"
        or summary.get("official_approval_status") != "NOT_GRANTED"
        or type(summary.get("products")) is not int
        or summary.get("products") <= 0
        or type(summary.get("scenario_count")) is not int
        or summary.get("scenario_count") != 2
    ):
        raise AdvisorySummaryError("Pinned summary status is invalid.")
    recommendation = summary.get("final_recommendation")
    if (
        not isinstance(recommendation, dict)
        or set(recommendation) != {"status", "distribution_model", "basis"}
        or recommendation.get("status") != "READY"
        or recommendation.get("distribution_model") not in {"CENTRALIZED", "DECENTRALIZED"}
        or recommendation.get("basis") != "EXISTING_WEIGHTED_EVALUATION"
    ):
        raise AdvisorySummaryError("Pinned summary recommendation is invalid.")
    return summary


def build_summary_envelope(record: dict, generated_at_utc: str) -> bytes:
    """Build a compact summary only from the approved immutable advisory record."""
    advisory_id = SOURCE["advisory_id"]
    if not isinstance(record, dict) or hashlib.sha256(canonical_bytes(record)).hexdigest() != advisory_id:
        raise AdvisorySummaryError("Pinned advisory record verification failed.")
    for name, expected in SOURCE.items():
        if name == "advisory_id":
            continue
        record_name = {
            "artifact_sha256": "input_tables_artifact",
            "artifact_bytes": None,
            "input_tables_sha256": "input_tables_sha256",
            "forecast_sha256": "forecast_sha256",
            "forecast_bytes": None,
            "full_response_sha256": None,
        }[name]
        if record_name and record.get(record_name) != expected:
            raise AdvisorySummaryError("Pinned advisory source binding is invalid.")
    if generated_at_utc != SUMMARY_GENERATED_AT:
        raise AdvisorySummaryError("Summary generation timestamp does not match manifest.")

    backend_root = Path(__file__).resolve().parents[1] / "backend-test"
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))
    from services.capstone_results import CONTRACT_VERSION, conditional_advisory_response

    if CONTRACT_VERSION != SUMMARY_CALCULATION_VERSION:
        raise AdvisorySummaryError("Summary calculation version is not current.")
    response = conditional_advisory_response(dict(record, advisory_id=advisory_id))
    if hashlib.sha256(canonical_bytes(response)).hexdigest() != SOURCE["full_response_sha256"]:
        raise AdvisorySummaryError("Pinned advisory response verification failed.")
    summary = {
        "official": False,
        "evaluation_status": response["evaluation_status"],
        "evaluation_scope": response["evaluation_scope"],
        "official_approval_status": response["official_approval_status"],
        "products": response["products"],
        "scenario_count": len(response["scenario_evidence"]),
        "final_recommendation": response["final_recommendation"],
    }
    envelope = {
        "schema": SUMMARY_SCHEMA,
        "generated_at_utc": generated_at_utc,
        "calculation_version": CONTRACT_VERSION,
        "source": SOURCE,
        "summary": summary,
    }
    payload = canonical_bytes(envelope)
    validate_summary_bytes(payload)
    return payload
