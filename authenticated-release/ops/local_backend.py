"""WSL-only read-only MedTek server. No cloud settings are loaded."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home() / ".local/share/medtek-offline"
sys.path[:0] = [str(ROOT / name) for name in ("backend-test", "scripts")]
DATABASES = {
    "historical-and-legacy.sqlite": "f1e61672364cc11e34bf46ee8afc22a295afcb1d7af03cee21c96051b4cd12a0",
    "state/catalog.db": "4090fe947ed5a966f36e9b0362cb6bc5959f40fcbb87da73d000fbb1c1ab8ded",
}
VARIABLES = {
    "model_selection.csv": "MEDTEK_ACTIVE_SELECTION_PATH",
    "SCENARIO_A_FORECAST.csv": "MEDTEK_ACTIVE_FORECAST_PATH",
    "shares.csv": "MEDTEK_REGIONAL_SHARES_PATH",
    "Sales_SKU_Week_Scenarios.csv": "MEDTEK_REVISED_HISTORY_SOURCE",
}


def verify(path, digest):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise RuntimeError(f"Unexpected evidence digest for {path.name}")


def prepare(runtime):
    os.umask(0o077)
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if HOME.is_symlink() or HOME.stat().st_uid != os.getuid() or HOME.stat().st_mode & 0o077:
        raise RuntimeError("Local data directory must be private to this user")
    files = json.loads((ROOT / "deploy/private-evidence-manifest.json").read_text())["files"]
    sources = [(name, digest, runtime / name if runtime else None)
               for name, digest in DATABASES.items()]
    for item in files:
        name = item["filename"]
        sources.append((name, item["sha256"], ROOT / item["mount_path"].removeprefix("/app/")))
        os.environ[VARIABLES.get(name, "MEDTEK_ADVISORY_ARTIFACT_PATH")] = str(HOME / name)
    os.environ["MEDTEK_ADVISORY_FORECAST_PATH"] = os.environ["MEDTEK_ACTIVE_FORECAST_PATH"]
    os.environ["MEDTEK_EVIDENCE_STORAGE_MODE"] = "local"
    for name, digest, source in sources:
        target = HOME / name
        if runtime and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=HOME) as tmp:
                copy = Path(tmp) / "input"
                shutil.copyfile(source, copy)
                verify(copy, digest)
                copy.chmod(0o400)
                copy.replace(target)
        else:
            verify(target, digest)


def readonly_connection():
    def uri(name):
        return (HOME / name).as_uri() + "?mode=ro&immutable=1"

    db = sqlite3.connect(uri("historical-and-legacy.sqlite"), uri=True, check_same_thread=False)
    db.execute("ATTACH DATABASE ? AS medtek_research_archive", (uri("state/catalog.db"),))
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    return db


def ready(conn):
    if conn.exec_driver_sql("PRAGMA query_only").scalar_one() != 1:
        raise RuntimeError("Read-only mode required")
    if conn.exec_driver_sql("SELECT count(*) FROM forecast_results").scalar_one() != 38272:
        raise RuntimeError("Unexpected forecast count")


def create_app():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import QueuePool
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from medtek_postgres_test_api import build_research_api
    from medtek_authenticated_postgres_api import secure_api
    from local_auth import LocalAuth

    engine = create_engine("sqlite://", creator=readonly_connection, poolclass=QueuePool,
                           hide_parameters=True)
    with engine.connect() as conn:
        ready(conn)

    def session():
        with Session(engine) as db:
            yield db

    app = secure_api(build_research_api(engine, session), LocalAuth(HOME), ready)
    from api.forecast_context import install_forecast_context
    install_forecast_context(app, HOME / "base_uom_evidence.csv")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    return app


if __name__ == "__main__":
    import uvicorn
    parser = argparse.ArgumentParser()
    parser.add_argument("--restore", type=Path, help="Backup runtime directory")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    prepare(args.restore)
    from local_auth import provision
    provision(HOME, args.reset_password)
    uvicorn.run(create_app(), host="127.0.0.1", port=8033, proxy_headers=False, access_log=False)
