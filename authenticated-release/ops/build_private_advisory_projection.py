"""Build the pinned research advisory locally without copying the input archive.

The output contains modeled costs and scores. Store it outside the repository.
"""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from verified_advisory_summary import SOURCE, canonical_bytes
from services.capstone_results import conditional_advisory_response

CATALOG_SHA = "4090fe947ed5a966f36e9b0362cb6bc5959f40fcbb87da73d000fbb1c1ab8ded"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.catalog.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != CATALOG_SHA:
            parser.error("Catalog does not match the pinned source")
    db = sqlite3.connect(args.catalog.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        rows = db.execute("SELECT body FROM documents WHERE kind=? AND id=?",
                          ("conditional_advisory", SOURCE["advisory_id"])).fetchall()
    finally:
        db.close()
    if len(rows) != 1:
        raise ValueError("Pinned advisory record unavailable")
    record = json.loads(rows[0][0])
    if hashlib.sha256(canonical_bytes(record)).hexdigest() != SOURCE["advisory_id"]:
        raise ValueError("Advisory identity mismatch")
    payload = canonical_bytes(conditional_advisory_response(dict(record, advisory_id=SOURCE["advisory_id"])))
    digest = hashlib.sha256(payload).hexdigest()
    if digest != SOURCE["full_response_sha256"] or len(payload) > 16 * 1024 * 1024:
        raise ValueError("Advisory response does not match the pinned projection")
    with args.output.open("xb") as stream:
        stream.write(payload)
    print("SHA256:", digest, "bytes:", len(payload))


if __name__ == "__main__":
    main()
