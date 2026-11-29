#!/usr/bin/env python3
"""Verify release evidence inputs against the checked-in integrity manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path


MANIFEST = Path(__file__).resolve().parent / "private-evidence-manifest.json"


def digest_file(path: Path) -> tuple[int, str]:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError
        digest = hashlib.sha256()
        size = 0
        with os.fdopen(fd, "rb", closefd=False) as stream:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                digest.update(chunk)
        after = os.fstat(fd)
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ValueError
        return size, digest.hexdigest()
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--forecast", required=True, type=Path)
    parser.add_argument("--revised-history", required=True, type=Path)
    args = parser.parse_args()
    supplied = {
        "capstone_advisory_artifact": args.artifact,
        "advisory_forecast_input": args.forecast,
        "revised_history_scenario": args.revised_history,
    }
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        records = {item["purpose"]: item for item in manifest["files"]}
        if set(records) != set(supplied):
            raise ValueError
        for purpose, path in supplied.items():
            record = records[purpose]
            if path.is_symlink():
                raise ValueError
            size, digest = digest_file(path)
            if size != record["bytes"] or digest != record["sha256"]:
                print(f"EVIDENCE_INTEGRITY: FAIL ({purpose}; payload details suppressed)", flush=True)
                return 1
            print(f"EVIDENCE_INTEGRITY: PASS ({purpose}; size and SHA-256 match)", flush=True)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        print("EVIDENCE_INTEGRITY: BLOCKED (missing, unsafe, or unreadable evidence input)", flush=True)
        return 2
    print("EVIDENCE_MANIFEST: PASS (3/3 verified)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
