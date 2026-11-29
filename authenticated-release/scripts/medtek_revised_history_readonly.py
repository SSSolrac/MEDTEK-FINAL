from pathlib import Path
import hashlib
import os
import socket
import sys

ROOT = Path.home() / "Downloads/MedTek-Supabase-Migration"
BACKEND = ROOT / "backend-test"

SOURCE = (
    Path.home()
    / "Downloads/MedTek-Exact-Final-System"
    / "runtime/revised-history"
    / "Sales_SKU_Week_Scenarios.csv"
)

EXPECTED_SHA = (
    "13361abe83cb8980b189097cbe09439d08603"
    "fad1b22fdd07772c8f09043b738"
)

HOST = "127.0.0.1"
PORT = 18018

print("=== MEDTEK ISOLATED REVISED HISTORY API ===")

assert BACKEND.is_dir()
assert SOURCE.is_file()
assert SOURCE.stat().st_size == 1160481

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)
    return digest.hexdigest()

assert sha256(SOURCE) == EXPECTED_SHA
print("PASS: Original revised-history CSV verified")

with socket.socket() as sock:
    assert sock.connect_ex((HOST, PORT)) != 0, (
        "Port 18018 is already occupied."
    )

# Set source before importing the route.
os.environ["MEDTEK_REVISED_HISTORY_SOURCE"] = str(SOURCE)

sys.path.insert(0, str(BACKEND))

from fastapi import FastAPI
from api.routes import revised_history
import uvicorn

assert revised_history.SOURCE_FILE == SOURCE.resolve()

routes = revised_history.router.routes

assert len(routes) == 1
assert routes[0].path == "/api/analytics/revised-scenario"
assert routes[0].methods == {"GET"}

# Validate the real source before starting the server.
data = revised_history.build_revised_history()

assert [item["year"] for item in data["years"]] == [
    2021, 2022, 2023, 2024
]

assert all(
    item["evidence_status"]
    == "MODELED_SCENARIO_NOT_OBSERVED_HISTORY"
    for item in data["years"]
)

app = FastAPI(
    title="MedTek Isolated Revised History API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

@app.get("/__test/health")
def health():
    return {
        "status": "READY",
        "source": "ORIGINAL_REVISED_HISTORY_CSV",
        "mode": "READ_ONLY",
        "scenario_years": [2021, 2022, 2023, 2024],
    }

app.include_router(revised_history.router)

assert sha256(SOURCE) == EXPECTED_SHA

print("PASS: Four revised-history years validated")
print("PASS: Evidence classification preserved")
print("PASS: Only revised-history GET router mounted")
print("PASS: Original CSV unchanged")

print("\n=== SERVICE ===")
print(f"Listening: http://{HOST}:{PORT}")
print(
    "Historical Analytics:",
    f"http://{HOST}:{PORT}/api/analytics/revised-scenario"
)
print("Official MedTek API: UNCHANGED")
print("Supabase database writes: NONE")
print("Supabase Storage writes: NONE")
print("\nPress CTRL+C to stop this server.\n")

uvicorn.run(
    app,
    host=HOST,
    port=PORT,
    access_log=False,
    log_level="info",
)
