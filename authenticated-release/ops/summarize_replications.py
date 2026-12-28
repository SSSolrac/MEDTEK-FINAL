"""Summarize an explicitly supplied JSON array of approved run results."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend-test"))
from analytics.simulation.replication_summary import summarize_replications


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize_replications(json.loads(args.results.read_text(encoding="utf-8"))), indent=2))
