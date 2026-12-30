"""Build a compact, private source-reference projection from the pinned archive."""
import argparse
import hashlib
from pathlib import Path

from research_references import project
from verified_advisory_summary import canonical_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    stat = args.archive.stat()
    if args.archive.is_symlink() or not args.archive.is_file():
        parser.error("Archive must be a regular file")
    result = project(args.archive, (stat.st_size, stat.st_mtime_ns))
    payload = canonical_bytes(result)
    if not result.get("rows") or len(payload) > 4 * 1024 * 1024:
        raise ValueError("Invalid source reference projection")
    with args.output.open("xb") as stream:
        stream.write(payload)
    print("SHA256:", hashlib.sha256(payload).hexdigest(), "bytes:", len(payload), "rows:", len(result["rows"]))


if __name__ == "__main__":
    main()
