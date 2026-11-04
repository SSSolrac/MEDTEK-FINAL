"""Explicit initialization only; GET routes never perform DDL."""
import sqlite3
from contextlib import closing
from database.staging_models import SCHEMA

def initialize(settings):
    settings.path().mkdir(parents=True,exist_ok=True)
    settings.database.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(settings.database)) as c:
        c.executescript(SCHEMA)
        c.commit()
