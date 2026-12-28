"""Start the loopback-only review app using authorized local evidence.

Run under Linux/WSL. Evidence is linked read-only by the application; only
the isolated local account is created. No Supabase settings are loaded.
"""
import argparse
import os
from pathlib import Path

import local_backend as local


def setup(runtime: Path):
    local.HOME = Path.home() / ".local/share/medtek-review"
    os.umask(0o077)
    local.HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    stat = local.HOME.stat()
    if local.HOME.is_symlink() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise RuntimeError("Review directory must be private to the current user.")
    from verified_advisory_summary import SOURCE
    from api.active_forecast import SELECTION_SHA256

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
    for name, source in sources.items():
        source = source.resolve(strict=True)
        target = local.HOME / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if target.is_symlink():
            if target.resolve(strict=True) != source:
                raise RuntimeError(f"Review evidence link differs: {name}")
        elif target.exists():
            raise RuntimeError(f"Refusing to overwrite review file: {name}")
        else:
            target.symlink_to(source)
    local.prepare(None)
    os.environ["MEDTEK_ADVISORY_ARTIFACT_PATH"] = str(sources[SOURCE["artifact_sha256"]].resolve())
    os.environ["MEDTEK_ADVISORY_FORECAST_PATH"] = str(sources["SCENARIO_A_FORECAST.csv"].resolve())
    os.environ["MEDTEK_REVISED_HISTORY_SOURCE"] = str(sources["Sales_SKU_Week_Scenarios.csv"].resolve())
    return local.HOME


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    home = setup(args.runtime.resolve(strict=True))
    from local_auth import provision
    provision(home, args.reset_password)
    print("Local login: owner@medtek.local", flush=True)
    print("Initial password is in ~/.local/share/medtek-review/initial-password", flush=True)
    import uvicorn
    uvicorn.run(local.create_app(), host="127.0.0.1", port=8033,
                proxy_headers=False, access_log=False)
