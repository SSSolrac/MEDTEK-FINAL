"""Shared database target selection for the API and local ingestion jobs."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIRECTORY / ".env")


def database_url():
    configured_path = os.getenv("MEDTEK_DATABASE_PATH")
    if configured_path:
        return URL.create("sqlite", database=str(Path(configured_path).resolve()))
    configured_url = os.getenv("DATABASE_URL")
    if configured_url:
        return make_url(configured_url)
    return URL.create(
        "sqlite", database=str(BACKEND_DIRECTORY / "data" / "medtek_dss.db")
    )


def sqlite_database_path():
    url = database_url()
    if not url.drivername.startswith("sqlite") or not url.database:
        raise RuntimeError("Monthly CSV ingestion requires a configured SQLite MedTek database.")
    path = Path(url.database)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()
