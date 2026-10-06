"""Exact-artifact import identities. No historical provenance is inferred."""

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile

from sqlalchemy import create_engine
from sqlalchemy.engine import URL

# Importing the connection module installs the application-wide SQLite FK hook.
from database import database as connection_setup  # noqa: F401


PRODUCTION_DATABASE = Path(__file__).resolve().parents[1] / "data" / "medtek_dss.db"
MANIFEST_VERSION = 1


def checked_database_path(database_path):
    """Phase 3B1 safety gate: production activation requires a later approval."""
    path = Path(database_path).resolve(strict=True)
    if path == PRODUCTION_DATABASE.resolve() or (PRODUCTION_DATABASE.exists() and os.path.samefile(path, PRODUCTION_DATABASE)):
        raise ValueError("Phase 3B1 forbids migration/import against production medtek_dss.db.")
    return path


@contextmanager
def import_transaction(database_path):
    path = checked_database_path(database_path)
    engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"timeout": 60})
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
    finally:
        engine.dispose()


@dataclass(frozen=True)
class Artifact:
    role: str
    source_filename: str
    sha256: str
    byte_size: int
    archive_path: Path
    content: bytes


@dataclass(frozen=True)
class Bundle:
    kind: str
    identity: str
    interpretation_version: str
    manifest_json: str
    artifacts: tuple[Artifact, ...]

    def content(self, role):
        return next(artifact.content for artifact in self.artifacts if artifact.role == role)


def snapshot_bundle(kind, artifact_paths, archive_dir, *, interpretation_version, forecast_run_id=None):
    archive_dir = Path(archive_dir).resolve()
    production_data = PRODUCTION_DATABASE.parent.resolve()
    if archive_dir.is_relative_to(production_data):
        raise ValueError("Phase 3B1 snapshots must be outside production data/.")
    artifacts = []
    for role, source in sorted(artifact_paths.items()):
        source = Path(source)
        content = source.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        destination = archive_dir / digest[:2] / digest
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if destination.read_bytes() != content:
                raise ValueError(f"Corrupt artifact archive: {destination}")
        else:
            # Publish a complete file atomically without overwriting an existing blob.
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                try:
                    temporary.write(content)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                except BaseException:
                    temporary_path.unlink(missing_ok=True)
                    raise
            try:
                try:
                    os.link(temporary_path, destination)
                except FileExistsError:
                    if destination.read_bytes() != content:
                        raise ValueError(f"Corrupt artifact archive: {destination}")
            finally:
                temporary_path.unlink(missing_ok=True)
        artifacts.append(Artifact(role, source.name, digest, len(content), destination, content))
    identity_manifest = {
        "manifest_version": MANIFEST_VERSION,
        "import_kind": kind,
        "interpretation_version": interpretation_version,
        "artifacts": [{"role": a.role, "sha256": a.sha256, "byte_size": a.byte_size} for a in artifacts],
    }
    if kind == "SIMULATION":
        if type(forecast_run_id) is not int or forecast_run_id <= 0:
            raise ValueError("An explicit positive forecast_run_id is required.")
        identity_manifest["linked_forecast_run_id"] = forecast_run_id
    canonical = json.dumps(identity_manifest, sort_keys=True, separators=(",", ":"))
    identity = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    manifest = dict(identity_manifest)
    manifest["artifacts"] = [
        dict(entry, source_filename=a.source_filename, archive_path=str(a.archive_path))
        for entry, a in zip(identity_manifest["artifacts"], artifacts)
    ]
    return Bundle(kind, identity, interpretation_version, json.dumps(manifest, sort_keys=True), tuple(artifacts))


def find_import(connection, bundle):
    column = "forecast_run_id" if bundle.kind == "FORECAST" else "simulation_run_id"
    row = connection.exec_driver_sql(
        f"SELECT {column} FROM run_imports WHERE import_kind = ? AND identity_sha256 = ?",
        (bundle.kind, bundle.identity),
    ).first()
    return row[0] if row else None


def register_import(connection, bundle, run_id):
    result = connection.exec_driver_sql(
        "INSERT INTO run_imports (import_kind, identity_sha256, manifest_version, interpretation_version, "
        "manifest_json, forecast_run_id, simulation_run_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (bundle.kind, bundle.identity, MANIFEST_VERSION, bundle.interpretation_version, bundle.manifest_json,
         run_id if bundle.kind == "FORECAST" else None, run_id if bundle.kind == "SIMULATION" else None),
    )
    connection.exec_driver_sql(
        "INSERT INTO import_artifacts (run_import_id, artifact_role, source_filename, sha256, byte_size, archive_path) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(result.lastrowid, a.role, a.source_filename, a.sha256, a.byte_size, str(a.archive_path)) for a in bundle.artifacts],
    )
