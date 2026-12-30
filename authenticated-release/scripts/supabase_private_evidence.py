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
from dataclasses import dataclass
from threading import Lock, RLock
from time import perf_counter

import httpx
from performance_metrics import request_id_context


BUCKET = "medtek-research-evidence"
MAX_CHUNKS = 4096
MAX_RETAIN_BYTES = 32 * 1024 * 1024
CHUNK_READ_BYTES = 1024 * 1024
@dataclass(frozen=True)
class _VerifiedEvidence:
    payload: bytes | None
    size: int
    first_chunk_etag: str | None


_CACHE: dict[str, _VerifiedEvidence] = {}
_CACHE_LOCK = RLock()
_CLIENT_LOCK = Lock()
_HTTP_CLIENT: httpx.Client | None = None
_LOGGER = logging.getLogger(__name__)


def _http_client() -> httpx.Client:
    """Reuse warm TLS connections without retaining a user's auth headers."""
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None:
        with _CLIENT_LOCK:
            if _HTTP_CLIENT is None:
                _HTTP_CLIENT = httpx.Client(
                    timeout=httpx.Timeout(
                        connect=10.0, read=180.0, write=10.0, pool=10.0
                    ),
                    follow_redirects=False,
                    limits=httpx.Limits(
                        max_connections=10,
                        max_keepalive_connections=5,
                        keepalive_expiry=30.0,
                    ),
                )
    return _HTTP_CLIENT


def _revalidate_cached_access(
    client: httpx.Client,
    headers: dict[str, str],
    digest: str,
    evidence: _VerifiedEvidence,
    *,
    object_name: str | None = None,
) -> None:
    """Recheck the current JWT's Storage download permission before cache use."""
    probe_headers = {**headers, "Range": "bytes=0-0"}
    if evidence.first_chunk_etag:
        probe_headers["If-Match"] = evidence.first_chunk_etag
    try:
        with client.stream(
            "GET",
            _named_object_url(object_name) if object_name else _object_url(digest, 0),
            headers=probe_headers,
        ) as response:
            if response.status_code != 206:
                detail = _safe_response_detail(response)
                raise PrivateEvidenceError(
                    "Cached private evidence access could not be revalidated."
                    + (f" ({detail})." if detail else "")
                )
            content_range = response.headers.get("content-range", "")
            if not re.fullmatch(r"bytes 0-0/\d+", content_range):
                raise PrivateEvidenceError(
                    "Cached private evidence range response is invalid."
                )
            received = sum(len(block) for block in response.iter_bytes(2))
            if received != 1:
                raise PrivateEvidenceError(
                    "Cached private evidence range response is invalid."
                )
    except httpx.HTTPError:
        raise PrivateEvidenceError(
            "Private evidence authorization could not be revalidated."
        ) from None


def _response_error_payload(response: httpx.Response) -> dict | None:
    """Read only a small JSON Storage error body from a streamed response."""
    try:
        raw = bytearray()
        for block in response.iter_bytes(1024):
            if len(raw) + len(block) > 4096:
                return None
            raw.extend(block)
        payload = json.loads(raw)
    except (ValueError, httpx.HTTPError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _safe_payload_detail(payload: dict | None) -> str:
    """Return a small, credential-scrubbed Storage error hint for server logs."""
    if payload is None:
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


def _safe_response_detail(response: httpx.Response) -> str:
    return _safe_payload_detail(_response_error_payload(response))


def _is_missing_object(payload: dict | None) -> bool:
    """Supabase Storage reports absent objects as HTTP 400 with an embedded 404."""
    if payload is None:
        return False
    status = payload.get("statusCode")
    return str(status) == "404" and payload.get("error") == "not_found"


class PrivateEvidenceError(RuntimeError):
    """Raised when the pinned private object is missing or fails integrity."""


class PrivateEvidenceNotFound(PrivateEvidenceError):
    """Raised only when a requested pinned object is absent from Storage."""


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


def _named_object_url(object_name: str) -> str:
    """Build a URL for an explicitly permitted derived evidence layout."""
    if object_name not in {"medtek-provisional-categories.csv", "medtek-reconciled-categories.csv", "medtek-private-advisory.json", "medtek-private-source-references.json", "medtek-exploratory-replications.json", "medtek-observed-conversions.csv"} and not re.fullmatch(r"sha256/[0-9a-f]{64}/summary/0000", object_name):
        raise PrivateEvidenceError("Private evidence object path is invalid.")
    base = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not base.startswith("https://"):
        raise PrivateEvidenceError("Private evidence service is not configured.")
    return f"{base}/storage/v1/object/authenticated/{BUCKET}/{object_name}"


def _verify(
    access_token: str | None,
    digest: str,
    expected_size: int,
    *,
    retain: bool,
) -> bytes | None:
    started = perf_counter()
    if not isinstance(access_token, str) or not access_token:
        raise PrivateEvidenceError("Authenticated evidence access is required.")
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or expected_size <= 0:
        raise PrivateEvidenceError("Pinned evidence identity is invalid.")
    if retain and expected_size > MAX_RETAIN_BYTES:
        raise PrivateEvidenceError("This evidence is too large for in-memory retention.")

    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not key:
        raise PrivateEvidenceError("Private evidence service is not configured.")
    # Validate the URL configuration even for a cache hit. A previously
    # populated process cache must not mask a broken or changed project setup.
    _object_url(digest, 0)

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/octet-stream",
    }
    client = _http_client()
    with _CACHE_LOCK:
        cached = _CACHE.get(digest)
    if cached is not None:
        if cached.size != expected_size:
            raise PrivateEvidenceError("Pinned evidence size does not match its cache entry.")
        if retain and cached.payload is None:
            raise PrivateEvidenceError("Verified evidence cache is incomplete.")
        _revalidate_cached_access(client, headers, digest, cached)
        _LOGGER.info(
            "private_evidence_verified request_id=%s digest=%s bytes=%d mode=warm duration_ms=%.1f",
            request_id_context.get(),
            digest,
            expected_size,
            (perf_counter() - started) * 1000,
        )
        return cached.payload if retain else None

    hasher = hashlib.sha256()
    collected = bytearray() if retain else None
    total = 0
    first_chunk_etag = None
    chunks_read = 0

    # Serialize first reads in each process. This avoids concurrent cold
    # requests multiplying storage egress and memory use for the same object.
    with _CACHE_LOCK:
        cached = _CACHE.get(digest)
        if cached is not None:
            if cached.size != expected_size:
                raise PrivateEvidenceError(
                    "Pinned evidence size does not match its cache entry."
                )
            if retain and cached.payload is None:
                raise PrivateEvidenceError("Verified evidence cache is incomplete.")
            _revalidate_cached_access(client, headers, digest, cached)
            _LOGGER.info(
                "private_evidence_verified request_id=%s digest=%s bytes=%d mode=warm duration_ms=%.1f",
                request_id_context.get(),
                digest,
                expected_size,
                (perf_counter() - started) * 1000,
            )
            return cached.payload if retain else None

        try:
            for chunk_index in range(MAX_CHUNKS):
                chunks_read += 1
                with client.stream(
                    "GET", _object_url(digest, chunk_index), headers=headers
                ) as response:
                    if response.status_code == 404:
                        break
                    if response.status_code != 200:
                        payload = _response_error_payload(response)
                        if response.status_code == 400 and _is_missing_object(payload):
                            # Storage's object API encodes a missing chunk as
                            # HTTP 400 + {statusCode:404,error:not_found}.
                            # It is the normal end-of-sequence only after at
                            # least one chunk; a missing first chunk remains an
                            # error and cannot pass the size/hash checks.
                            if total > 0:
                                break
                        detail = _safe_payload_detail(payload)
                        raise PrivateEvidenceError(
                            f"Private evidence request returned HTTP {response.status_code}"
                            + (f" ({detail})." if detail else ".")
                        )
                    if chunk_index == 0:
                        first_chunk_etag = response.headers.get("etag")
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
            _CACHE[digest] = _VerifiedEvidence(
                verified, expected_size, first_chunk_etag
            )
            _LOGGER.info(
                "private_evidence_verified request_id=%s digest=%s bytes=%d chunks=%d mode=cold duration_ms=%.1f",
                request_id_context.get(),
                digest,
                expected_size,
                chunks_read,
                (perf_counter() - started) * 1000,
            )
            return verified
        _CACHE[digest] = _VerifiedEvidence(
            None, expected_size, first_chunk_etag
        )
        _LOGGER.info(
            "private_evidence_verified request_id=%s digest=%s bytes=%d chunks=%d mode=cold duration_ms=%.1f",
            request_id_context.get(),
            digest,
            expected_size,
            chunks_read,
            (perf_counter() - started) * 1000,
        )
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


def read_verified_bytes_at_path(
    access_token: str | None,
    digest: str,
    expected_size: int,
    object_name: str,
) -> bytes:
    """Read one small, hash-pinned summary under a pinned evidence folder.

    Object paths are restricted to approved derived evidence layouts.
    Authorization still comes from the caller's JWT and Storage RLS; the bytes
    are cached only after their independent size and SHA-256 checks pass.
    """
    started = perf_counter()
    if not isinstance(access_token, str) or not access_token:
        raise PrivateEvidenceError("Authenticated evidence access is required.")
    if (
        not re.fullmatch(r"[0-9a-f]{64}", digest)
        or expected_size <= 0
        or expected_size > MAX_RETAIN_BYTES
    ):
        raise PrivateEvidenceError("Pinned evidence identity is invalid.")
    url = _named_object_url(object_name)
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not key:
        raise PrivateEvidenceError("Private evidence service is not configured.")
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/octet-stream",
    }
    cache_key = f"{digest}:{object_name}"
    client = _http_client()

    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            if cached.size != expected_size or cached.payload is None:
                raise PrivateEvidenceError(
                    "Pinned private summary does not match its cache entry."
                )
            _revalidate_cached_access(
                client, headers, digest, cached, object_name=object_name
            )
            _LOGGER.info(
                "private_evidence_verified request_id=%s digest=%s bytes=%d mode=warm duration_ms=%.1f",
                request_id_context.get(),
                digest,
                expected_size,
                (perf_counter() - started) * 1000,
            )
            return cached.payload

        try:
            with client.stream("GET", url, headers=headers) as response:
                if response.status_code != 200:
                    payload = _response_error_payload(response)
                    if response.status_code == 404 or (
                        response.status_code == 400 and _is_missing_object(payload)
                    ):
                        raise PrivateEvidenceNotFound(
                            "Pinned private evidence object is unavailable."
                        )
                    detail = _safe_payload_detail(payload)
                    raise PrivateEvidenceError(
                        f"Private evidence request returned HTTP {response.status_code}"
                        + (f" ({detail})." if detail else ".")
                    )
                etag = response.headers.get("etag")
                hasher = hashlib.sha256()
                collected = bytearray()
                total = 0
                for block in response.iter_bytes(CHUNK_READ_BYTES):
                    if not block:
                        continue
                    total += len(block)
                    if total > expected_size:
                        raise PrivateEvidenceError(
                            "Private evidence size does not match its pin."
                        )
                    hasher.update(block)
                    collected.extend(block)
        except httpx.HTTPError:
            raise PrivateEvidenceError(
                "Private evidence service is unavailable."
            ) from None

        if total != expected_size or hasher.hexdigest() != digest:
            raise PrivateEvidenceError(
                "Private evidence integrity verification failed."
            )
        verified = bytes(collected)
        _CACHE[cache_key] = _VerifiedEvidence(verified, expected_size, etag)
        _LOGGER.info(
            "private_evidence_verified request_id=%s digest=%s bytes=%d mode=cold duration_ms=%.1f",
            request_id_context.get(),
            digest,
            expected_size,
            (perf_counter() - started) * 1000,
        )
        return verified


def verify_streamed_object(
    access_token: str | None, digest: str, expected_size: int
) -> tuple[str, int]:
    """Hash a large object in order without writing it to Vercel's filesystem."""
    _verify(access_token, digest, expected_size, retain=False)
    return digest, expected_size
