"""Prepare the pinned, private advisory summary from verified source artifacts.

This script never changes the application source data. It refuses to publish a
summary if either source file, the immutable advisory record, or the existing
full-response digest differs from the pinned production evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path

from research_evidence_integrity import sha256_file
from verified_advisory_summary import (
    SOURCE,
    SUMMARY_BYTES,
    SUMMARY_GENERATED_AT,
    SUMMARY_SHA256,
    build_summary_envelope,
)


def _read_regular_json(path: Path) -> dict:
    path = Path(path)
    if path.is_symlink():
        raise ValueError("The advisory record path must not be a symlink.")
    info = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("The advisory record must be a regular file.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("The advisory record must contain a JSON object.")
    return value


def _verified_source(path: Path, expected_size: int, expected_hash: str) -> None:
    if Path(path).stat(follow_symlinks=False).st_size != expected_size:
        raise ValueError("A pinned source file has an unexpected size.")
    if sha256_file(path) != expected_hash:
        raise ValueError("A pinned source file failed SHA-256 verification.")


def prepare(
    *, artifact_path: Path, forecast_path: Path, record_path: Path, output_path: Path
) -> dict:
    _verified_source(artifact_path, SOURCE["artifact_bytes"], SOURCE["artifact_sha256"])
    _verified_source(forecast_path, SOURCE["forecast_bytes"], SOURCE["forecast_sha256"])
    record = _read_regular_json(record_path)
    payload = build_summary_envelope(record, SUMMARY_GENERATED_AT)
    digest = hashlib.sha256(payload).hexdigest()
    if len(payload) != SUMMARY_BYTES or digest != SUMMARY_SHA256:
        raise ValueError("Generated summary differs from the pinned production manifest.")

    output_path = Path(output_path)
    if output_path.exists():
        if output_path.is_symlink() or output_path.read_bytes() != payload:
            raise ValueError("Refusing to overwrite a different summary file.")
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=".medtek-summary-", dir=output_path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary_name, output_path)
        except FileExistsError:
            if output_path.read_bytes() != payload:
                raise ValueError("Refusing to overwrite a different summary file.") from None
        finally:
            Path(temporary_name).unlink(missing_ok=True)

    if output_path.stat(follow_symlinks=False).st_size != len(payload):
        raise ValueError("Prepared summary size verification failed.")
    if sha256_file(output_path) != digest:
        raise ValueError("Prepared summary checksum verification failed.")
    return {
        "summary_bytes": len(payload),
        "summary_sha256": digest,
        "summary_path": str(output_path),
        "storage_path": "sha256/" + SOURCE["artifact_sha256"] + "/summary/0000",
        "source_artifact_bytes": SOURCE["artifact_bytes"],
        "source_artifact_sha256": SOURCE["artifact_sha256"],
        "forecast_bytes": SOURCE["forecast_bytes"],
        "forecast_sha256": SOURCE["forecast_sha256"],
        "advisory_id": SOURCE["advisory_id"],
        "full_response_sha256": SOURCE["full_response_sha256"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--forecast", required=True, type=Path)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(
        artifact_path=args.artifact,
        forecast_path=args.forecast,
        record_path=args.record,
        output_path=args.output,
    ), sort_keys=True))


if __name__ == "__main__":
    main()
