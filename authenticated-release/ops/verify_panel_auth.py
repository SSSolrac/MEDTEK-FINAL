"""Exercise the loopback application in an isolated temporary Linux runtime.

The authorized runtime is linked read-only. Only temporary local authentication
state is created. No cloud service or saved research data is modified.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile

import local_backend as local


def verify(runtime):
    from fastapi.testclient import TestClient
    from api.active_forecast import SELECTION_SHA256
    from verified_advisory_summary import SOURCE
    from local_auth import provision

    report = (local.ROOT / "deploy/FINAL_ACCEPTANCE_REPORT.md").read_text(encoding="utf-8")
    hashes = dict(re.findall(r"`(/api/[^\x60]+)` \| `([a-f0-9]{64})`", report))
    if len(hashes) != 6:
        raise RuntimeError("Missing canonical expectations")
    inputs = runtime / "prepared-inputs/inputs"
    blobs = runtime / "state/blobs/sha256"
    sources = {
        "historical-and-legacy.sqlite": runtime / "historical-and-legacy.sqlite",
        "state/catalog.db": runtime / "state/catalog.db",
        "model_selection.csv": blobs / SELECTION_SHA256,
        SOURCE["artifact_sha256"]: blobs / SOURCE["artifact_sha256"],
        "SCENARIO_A_FORECAST.csv": inputs / "SCENARIO_A_FORECAST.csv",
        "shares.csv": inputs / "references/shares.csv",
        "Sales_SKU_Week_Scenarios.csv": runtime / "revised-history/Sales_SKU_Week_Scenarios.csv",
        "base_uom_evidence.csv": inputs / "references/base_uom_evidence.csv",
    }
    with tempfile.TemporaryDirectory(prefix="medtek-panel-check-") as directory:
        local.HOME = Path(directory) / "private"
        local.HOME.mkdir(mode=0o700)
        for name, source in sources.items():
            target = local.HOME / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            target.symlink_to(source.resolve(strict=True))
        local.prepare(None)
        # The application rejects symlinked evidence paths. Point its read-only
        # verifier at the original verified files after provisioning the sandbox.
        os.environ["MEDTEK_ADVISORY_ARTIFACT_PATH"] = str(sources[SOURCE["artifact_sha256"]].resolve())
        os.environ["MEDTEK_ADVISORY_FORECAST_PATH"] = str(sources["SCENARIO_A_FORECAST.csv"].resolve())
        os.environ["MEDTEK_REVISED_HISTORY_SOURCE"] = str(sources["Sales_SKU_Week_Scenarios.csv"].resolve())
        provision(local.HOME, False)
        password = (local.HOME / "initial-password").read_text().strip()
        with TestClient(local.create_app(), base_url="http://localhost:5174",
                        headers={"Origin": "http://localhost:5174"}) as client:
            assert client.get("/api/readyz").status_code == 200
            assert client.get("/api/analytics").status_code == 401
            assert client.get("/api/simulation/replication-evidence").status_code == 401
            assert client.get("/api/forecast-trace").status_code == 401
            login = {"email": "owner@medtek.local", "password": password}
            assert client.post("/api/auth/login", json=login,
                               headers={"Origin": "https://invalid.example"}).status_code == 403
            assert client.post("/api/auth/login", json=login).status_code == 200
            assert client.get("/api/simulation/replication-evidence").status_code == 200
            trace = client.get("/api/forecast-trace", params={
                "period": "2026", "product": "All Products", "region": "All Regions",
                "quantity": "329", "view": "weekly", "precision": 0,
            })
            trace.raise_for_status()
            assert trace.json()["grouping"] == "week-start"
            cookies = dict(client.cookies)
            for path, expected in hashes.items():
                response = client.get(path)
                response.raise_for_status()
                canonical = json.dumps(response.json(), sort_keys=True, separators=(",", ":"),
                                       ensure_ascii=False, allow_nan=False).encode()
                if hashlib.sha256(canonical).hexdigest() != expected:
                    raise RuntimeError("Canonical response mismatch: " + path)
            for path in ("/api/forecast-options?include_default_forecast=true",
                         "/api/forecast-context?product=All%20Products&period=2026&region=All%20Regions",
                         "/api/simulation/capstone/references",
                         "/api/analytics/revised-scenario"):
                client.get(path).raise_for_status()
            assert client.post("/api/auth/logout").status_code == 204
            client.cookies.update(cookies)
            assert client.get("/api/analytics").status_code == 401
    print("PASS: isolated local authentication, six canonical responses, context and logout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, type=Path)
    verify(parser.parse_args().runtime.resolve())
