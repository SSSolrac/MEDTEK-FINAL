import os
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from database.database import _engine_pool_options


def test_postgres_engine_uses_configured_bounded_pool():
    url = URL.create(
        "postgresql+psycopg",
        username="readonly-test",
        password="not-used",
        host="127.0.0.1",
        database="test",
    )
    with patch.dict(os.environ, {"MEDTEK_DB_POOL_SIZE": "1"}):
        options = _engine_pool_options(url)

    engine = create_engine(url, **options)
    try:
        assert engine.pool.size() == 1
        assert engine.pool._max_overflow == 0
    finally:
        engine.dispose()


def test_pool_limit_rejects_invalid_values():
    url = URL.create("postgresql+psycopg", host="127.0.0.1", database="test")
    with patch.dict(os.environ, {"MEDTEK_DB_POOL_SIZE": "10"}):
        with pytest.raises(RuntimeError, match="from 1 through 3"):
            _engine_pool_options(url)


def test_sqlite_engine_does_not_receive_postgres_pool_options():
    url = URL.create("sqlite", database=":memory:")
    with patch.dict(os.environ, {"MEDTEK_DB_POOL_SIZE": "invalid"}):
        assert _engine_pool_options(url) == {}
