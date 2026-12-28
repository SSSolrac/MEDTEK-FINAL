"""Exercise the local Vite proxy without logging credentials or response bodies."""
import hashlib
import json
import re
from pathlib import Path
import getpass
import httpx

origin = "http://127.0.0.1:5174"
report = (Path(__file__).resolve().parents[1] / "deploy/FINAL_ACCEPTANCE_REPORT.md").read_text()
hashes = dict(re.findall(r"`(/api/[^\x60]+)` \| `([a-f0-9]{64})`", report))
if len(hashes) != 6:
    raise RuntimeError("Missing canonical expectations")
initial = Path.home() / ".local/share/medtek-offline/initial-password"
password = initial.read_text().strip() if initial.exists() else getpass.getpass()
with httpx.Client(base_url=origin, headers={"Origin": origin}, trust_env=False, timeout=120) as client:
    def check(path, response, expected=200):
        print(path, response.status_code, flush=True)
        if response.status_code != expected:
            raise RuntimeError(path)
    check("ready", client.get("/api/readyz"))
    check("anonymous", client.get("/api/analytics"), 401)
    login = "/api/auth/login"
    invalid = dict(email="owner@medtek.local", password="incorrect")
    check("foreign origin", client.post(login, json=invalid, headers={"Origin":"https://invalid.example"}), 403)
    check("invalid password", client.post(login, json=invalid), 401)
    check("login", client.post(login, json=dict(invalid, password=password)))
    saved = dict(client.cookies)
    failures = []
    try:
        for path in ["/api/auth/me", *hashes, "/api/simulation/capstone/advisory-summary",
                     "/api/assumptions?simulation_run_id=1", "/api/analytics",
                     "/api/analytics/revised-scenario", "/api/acceptance",
                     "/api/forecast-options?include_default_forecast=true",
                     "/api/forecasts/export", "/api/archive/forecast-options"]:
            response = client.get(path)
            result = response.status_code == 200
            if result and path in hashes:
                data = json.dumps(response.json(), sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False, allow_nan=False).encode()
                result = hashlib.sha256(data).hexdigest() == hashes[path]
            print(path, response.status_code, "PASS" if result else "FAIL", flush=True)
            if not result:
                failures.append(path)
    finally:
        check("logout", client.post("/api/auth/logout"), 204)
        client.cookies.update(saved)
        check("revoked session", client.get("/api/analytics"), 401)
    if failures:
        raise SystemExit(str(failures))
