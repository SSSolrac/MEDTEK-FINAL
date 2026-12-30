"""Read-only, opt-in summaries of separately approved simulation results."""
import hashlib
import json
import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from analytics.simulation.replication_summary import summarize_replications

router = APIRouter(prefix="/api")
MAX_BYTES = 1024 * 1024


def parse_evidence(raw, digest):
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Evidence identity mismatch")
    document = json.loads(raw)
    if not isinstance(document, dict) or document.get("schema") != "MEDTEK_REPLICATIONS_V1":
        raise ValueError("Unsupported evidence format")
    for field in ("scope", "unit", "approval_reference"):
        if not isinstance(document.get(field), str) or not 0 < len(document[field].strip()) <= 200:
            raise ValueError("Evidence metadata missing")
    records = document.get("records")
    if not isinstance(records, list) or not 2 <= len(records) <= 10000:
        raise ValueError("Invalid replication count")
    summary = summarize_replications(records)
    if not re.fullmatch(r"[0-9a-f]{64}", summary["workload_hash"]):
        raise ValueError("Workload hash required")
    return {"available": True, "scope": document["scope"], "unit": document["unit"],
            "approvalReference": document["approval_reference"], "sha256": digest,
            "summary": summary}


@router.get("/simulation/replication-evidence")
def replication_evidence(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    digest = os.getenv("MEDTEK_REPLICATION_EVIDENCE_SHA256", "").strip()
    size = os.getenv("MEDTEK_REPLICATION_EVIDENCE_BYTES", "").strip()
    path = os.getenv("MEDTEK_REPLICATION_EVIDENCE_PATH", "").strip()
    if not digest and not size and not path:
        return {"available": False, "reason": "No approved independent-run evidence is configured."}
    try:
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not size.isdigit() or not 0 < int(size) <= MAX_BYTES:
            raise ValueError("Invalid evidence pin")
        if os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower() == "supabase":
            from supabase_private_evidence import read_verified_bytes
            raw = read_verified_bytes(getattr(request.state, "medtek_storage_access_token", None), digest, int(size))
        else:
            if not path:
                raise ValueError("Evidence path missing")
            with Path(path).open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
        if len(raw) != int(size):
            raise ValueError("Evidence size mismatch")
        return parse_evidence(raw, digest)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RuntimeError):
        raise HTTPException(503, "Independent-run evidence is unavailable or invalid.",
                            headers={"Cache-Control": "no-store"}) from None
