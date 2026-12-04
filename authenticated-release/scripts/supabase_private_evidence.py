"""Read hash-pinned evidence from private Supabase Storage with a user JWT.

The caller must already have authenticated the request and enforced MedTek's
approved-user allowlist. Storage RLS remains the second authorization layer.
Small files are kept in process memory after integrity verification. Large
artifacts are streamed for hashing and only their verified identity is cached.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from threading import RLock

import httpx


BUCKET = "medtek-research-evidence"
MAX_CHUNKS = 4096
MAX_RETAIN_BYTES = 32 * 1024 * 1024
CHUNK_READ_BYTES = 1024 * 1024
_CACHE: dict[str, bytes | bool] = {}
_CACHE_LOCK = RLock()
_LOGGER = logging.getLogger(__name__)


def _safe_response_detail(response: httpx.Response) -> str:
    """Return a small, credential-scrubbed Storage error hint for server logs."""
    try:
        raw = bytearray()
        for block in response.iter_bytes(1024):
            if len(raw) + len(block) > 4096:
                return ""
            raw.extend(block)
        payload = json.loads(raw)
    except (ValueError, httpx.HTTPError, UnicodeDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    parts = []
    for key in ("statusCode", "error", "message"):
        value = payload.get(key)
        if isinstance(value, str):
            # Storage errors should be short strings; never pass bearer/JWT or
            # email shaped values through to logs even if a proxy echoes them.
            value = re.sub(r"(?i)bearer\s+\S+", "Bearer [redacted]", value)
            value = re.sub(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[redacted-jwt]", value)
            value = re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", "[redacted-email]", value, flags=re.I)
            parts.append(f"{key}={value[:180]}")
    return "; ".join(parts)[:500]


class PrivateEvidenceError(RuntimeError):
    """Raised when the pinned private object is missing or fails integrity."""


def enabled() -> bool:
    return os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower() == "supabase"


def _object_url(digest: str, chunk_index: int) -> str:
    base = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not base.startswith("https://"):
        raise PrivateEvidenceError("Private evidence service is not configured.")
    return (
        f"{base}/storage/v1/object/authenticated/{BUCKET}/"
        f"sha256/{digest}/{chunk_index:04d}"
    )


def _verify(
    access_token: str | None,
    digest: str,
    expected_size: int,
    *,
    retain: bool,
) -> bytes | None:
    if not isinstance(access_token, str) or not access_token:
        raise PrivateEvidenceError("Authenticated evidence access is required.")
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or expected_size <= 0:
        raise PrivateEvidenceError("Pinned evidence identity is invalid.")
    if retain and expected_size > MAX_RETAIN_BYTES:
        raise PrivateEvidenceError("This evidence is too large for in-memory retention.")

    cached = _CACHE.get(digest)
    if cached is not None:
        if retain:
            if not isinstance(cached, bytes):
                raise PrivateEvidenceError("Verified evidence cache is incomplete.")
            return cached
        return None

    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not key:
        raise PrivateEvidenceError("Private evidence service is not configured.")

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/octet-stream",
    }
    timeout = httpx.Timeout(connect=10.0, read=180.0, write=10.0, pool=10.0)
    hasher = hashlib.sha256()
    collected = bytearray() if retain else None
    total = 0

    # Serialize first reads in each process. This avoids concurrent cold
    # requests multiplying storage egress and memory use for the same object.
    with _CACHE_LOCK:
        cached = _CACHE.get(digest)
        if cached is not None:
            if retain and isinstance(cached, bytes):
                return cached
            if not retain:
                return None
            raise PrivateEvidenceError("Verified evidence cache is incomplete.")

        try:
            with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                for chunk_index in range(MAX_CHUNKS):
                    with client.stream(
                        "GET", _object_url(digest, chunk_index), headers=headers
                    ) as response:
                        if response.status_code == 404:
                            break
                        if response.status_code != 200:
                            detail = _safe_response_detail(response)
                            raise PrivateEvidenceError(
                                f"Private evidence request returned HTTP {response.status_code}"
                                + (f" ({detail})." if detail else ".")
                            )
                        for block in response.iter_bytes(CHUNK_READ_BYTES):
                            if not block:
                                continue
                            total += len(block)
                            if total > expected_size:
                                raise PrivateEvidenceError(
                                    "Private evidence size does not match its pin."
                                )
                            hasher.update(block)
                            if collected is not None:
                                collected.extend(block)
        except httpx.HTTPError:
            raise PrivateEvidenceError(
                "Private evidence service is unavailable."
            ) from None

        if total != expected_size or hasher.hexdigest() != digest:
            raise PrivateEvidenceError(
                "Private evidence integrity verification failed."
            )

        if collected is not None:
            verified = bytes(collected)
            _CACHE[digest] = verified
            return verified
        _CACHE[digest] = True
        return None


def read_verified_bytes(
    access_token: str | None, digest: str, expected_size: int
) -> bytes:
    """Return a small object only after its exact size and SHA-256 verify."""
    try:
        payload = _verify(access_token, digest, expected_size, retain=True)
        if payload is None:
            raise PrivateEvidenceError("Verified evidence is unavailable.")
        return payload
    except PrivateEvidenceError as exc:
        # These messages contain only fixed validation details or an HTTP
        # status. Never log the caller's access token or Storage response body.
        _LOGGER.warning("Private evidence read failed for %s: %s", digest, exc)
        raise


def verify_streamed_object(
    access_token: str | None, digest: str, expected_size: int
) -> tuple[str, int]:
    """Hash a large object in order without writing it to Vercel's filesystem."""
    _verify(access_token, digest, expected_size, retain=False)
    return digest, expected_size
