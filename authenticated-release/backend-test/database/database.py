import sqlite3
import os

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import declarative_base, sessionmaker

from database.db_config import database_url


DATABASE_URL = database_url()


def _engine_pool_options(url):
    """Honor the serverless connection budget for non-SQLite databases."""
    if url.drivername.startswith("sqlite"):
        return {}

    raw_size = os.getenv("MEDTEK_DB_POOL_SIZE", "1").strip()
    try:
        pool_size = int(raw_size)
    except ValueError:
        raise RuntimeError("MEDTEK_DB_POOL_SIZE must be an integer from 1 through 3.") from None
    if not 1 <= pool_size <= 3:
        raise RuntimeError("MEDTEK_DB_POOL_SIZE must be an integer from 1 through 3.")

    return {"pool_size": pool_size, "max_overflow": 0}


connect_args = {}

if DATABASE_URL.drivername.startswith("sqlite"):
    connect_args = {
        "check_same_thread": False
    }


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()


engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    **_engine_pool_options(DATABASE_URL),
)


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


Base = declarative_base()


def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
