"""Isolated, read-only PostgreSQL compatibility test API."""

import os
import logging
import json
from threading import Lock
from pathlib import Path
from time import perf_counter

from fastapi import APIRouter, FastAPI, HTTPException, Request
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from research_evidence_integrity import sha256_file
from performance_metrics import request_id_context

# Importing the original database module must never select
# the official SQLite database.
os.environ.pop("MEDTEK_DATABASE_PATH", None)
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from database.database import get_db
from api.routes.forecast import router as forecast_router
from api.routes.forecast import forecast_history_provider
from api.active_forecast import router as active_forecast_router
from api.forecast_context import install_hosted_forecast_context
from api.forecast_history import datamart_weekly_history
from api.routes.simulation import router as simulation_router
from api.routes.assumptions import router as assumptions_router
from api.routes.analytics import router as analytics_router
from api.routes.revised_history import router as revised_history_router
from api.historical_datamart import HistoricalSalesDataMart, historical_datamart

APPROVED = {
    "/api/forecast-options",
    "/api/forecasts",
    "/api/simulation/runs/latest",
    "/api/simulation/runs/{simulation_run_id}/evaluation",
    "/api/assumptions",
    "/api/analytics",
    "/api/simulation/runs/{simulation_run_id}/kpis",
    "/api/simulation/runs/{simulation_run_id}/costs",
    "/api/simulation/runs/{simulation_run_id}/recommendation",
}

# Exact byte length of the canonical, SHA-256-pinned full advisory response.
PRIVATE_ADVISORY_BYTES = 134095
PRIVATE_SOURCE_REFERENCES_SHA256 = "84d08c42966e79a6ebbe20189f33a9424efd905ad525fbdfe5b492d95f9ccb9b"
PRIVATE_SOURCE_REFERENCES_BYTES = 6302


def _database_password(environ=None):
    """Read a DB password from one explicit source without logging its value."""
    environ = os.environ if environ is None else environ
    direct = environ.get("PGPASSWORD", "")
    password_file = environ.get("PGPASSWORD_FILE", "")
    if direct and password_file:
        raise RuntimeError("Set only one of PGPASSWORD or PGPASSWORD_FILE.")
    if direct:
        return direct
    if not password_file:
        raise RuntimeError("Set PGPASSWORD or PGPASSWORD_FILE.")

    path = Path(password_file).expanduser()
    try:
        if path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK):
            raise RuntimeError("PGPASSWORD_FILE must be a readable regular file.")
        raw = path.read_bytes()
    except OSError:
        raise RuntimeError("PGPASSWORD_FILE must be a readable regular file.") from None
    if len(raw) > 65536:
        raise RuntimeError("PGPASSWORD_FILE is larger than the supported limit.")
    try:
        password = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise RuntimeError("PGPASSWORD_FILE must contain UTF-8 text.") from None
    if password.endswith("\n"):
        password = password[:-1]
        if password.endswith("\r"):
            password = password[:-1]
    if not password:
        raise RuntimeError("PGPASSWORD_FILE is empty.")
    return password


def create_app():
    required = (
        "PGHOST",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGSSLROOTCERT",
    )
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError(
            "Missing required database configuration: " + ", ".join(missing)
        )
    if not os.environ.get("PGPASSWORD") and not os.environ.get("PGPASSWORD_FILE"):
        raise RuntimeError("Missing required database configuration: PGPASSWORD or PGPASSWORD_FILE")
    if os.environ.get("PGSSLMODE", "verify-full").strip().casefold() != "verify-full":
        raise RuntimeError("PGSSLMODE must be verify-full.")

    try:
        port = int(os.environ["PGPORT"])
    except ValueError:
        raise RuntimeError("PGPORT must be an integer from 1 through 65535.") from None
    if not 1 <= port <= 65535:
        raise RuntimeError("PGPORT must be an integer from 1 through 65535.")

    ca_file = Path(os.environ["PGSSLROOTCERT"]).expanduser().resolve()
    if not ca_file.is_file() or not os.access(ca_file, os.R_OK):
        raise RuntimeError("PGSSLROOTCERT must name a readable CA certificate file.")

    url = URL.create(
        "postgresql+psycopg",
        username=os.environ["PGUSER"],
        password=_database_password(),
        host=os.environ["PGHOST"],
        port=port,
        database=os.environ["PGDATABASE"],
    )

    try:
        pool_size = int(os.environ.get("MEDTEK_DB_POOL_SIZE", "3"))
        if not 1 <= pool_size <= 3:
            raise ValueError("Database pool must contain one to three connections")
        engine = create_engine(
            url,
            # Supabase's restricted login has a five-connection cap shared
            # with other local tools and backend instances. Reserve two
            # slots for other authorized clients and never overflow the cap.
            pool_size=pool_size,
            max_overflow=0,
            pool_timeout=30,
            pool_recycle=300,
            connect_args={
                "sslmode": "verify-full",
                "sslrootcert": str(ca_file),
                "connect_timeout": 10,
                "options": (
                    "-c default_transaction_read_only=on "
                    "-c search_path=medtek_migration_v3"
                ),
            },
            hide_parameters=True,
            pool_pre_ping=True,
        )
    except Exception:
        # Avoid including connection configuration in startup errors.
        raise RuntimeError("Unable to initialize the PostgreSQL connection.") from None

    # Apply protection at the beginning of every transaction.
    @event.listens_for(engine, "begin")
    def enforce_read_only(connection):
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")

    performance_logger = logging.getLogger("medtek.performance")

    @event.listens_for(engine, "before_cursor_execute")
    def time_database_query(_connection, _cursor, _statement, _parameters, context, _executemany):
        context._medtek_query_started = perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def log_database_query(_connection, _cursor, _statement, _parameters, context, _executemany):
        started = getattr(context, "_medtek_query_started", None)
        if started is not None:
            performance_logger.info(
                "api_db_query request_id=%s duration_ms=%.1f",
                request_id_context.get(),
                (perf_counter() - started) * 1000,
            )

    def postgres_session():
        with Session(engine) as session:
            try:
                preflight_started = perf_counter()
                mode, schema = session.execute(
                    text("""
                        SELECT
                            current_setting('transaction_read_only'),
                            current_schema()
                    """)
                ).one()
                performance_logger.info(
                    "api_db_session_preflight request_id=%s duration_ms=%.1f",
                    request_id_context.get(),
                    (perf_counter() - preflight_started) * 1000,
                )

                if mode != "on" or schema != "medtek_migration_v3":
                    raise RuntimeError(
                        f"Unsafe database state: {mode}, {schema}"
                    )

                yield session
            finally:
                session.rollback()

    app = build_research_api(engine, postgres_session)
    register_postgres_health(app, engine)
    return app


def build_research_api(engine, read_session):
    app = FastAPI(
        title="MedTek PostgreSQL Compatibility Test",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.db_engine = engine

    app.dependency_overrides[get_db] = read_session
    app.dependency_overrides[forecast_history_provider] = lambda: (
        lambda db, run, products, region, first_week:
            datamart_weekly_history(db, first_week, region, len(products))
    )
    historical_mart = HistoricalSalesDataMart(engine)
    app.dependency_overrides[historical_datamart] = lambda: historical_mart

    found = set()

    for router in (forecast_router, simulation_router, assumptions_router, analytics_router):
        for route in router.routes:
            if route.path not in APPROVED:
                continue

            if route.methods != {"GET"}:
                raise RuntimeError(
                    f"Unexpected methods: {route.path}"
                )

            if route.path in found:
                raise RuntimeError(
                    f"Duplicate endpoint: {route.path}"
                )

            app.add_api_route(
                path=('/api/archive' + route.path[4:]) if route.path in ('/api/forecasts', '/api/forecast-options') else route.path,
                endpoint=route.endpoint,
                methods=["GET"],
                response_model=route.response_model,
                dependencies=route.dependencies,
                name=route.name,
            )

            found.add(route.path)

    if found != APPROVED:
        raise RuntimeError(
            f"Missing endpoints: {APPROVED - found}"
        )

    app.include_router(active_forecast_router)
    install_hosted_forecast_context(app)
    from api.forecast_history_context import router as forecast_history_context_router
    app.include_router(forecast_history_context_router)
    from api.replication_evidence import router as replication_evidence_router
    app.include_router(replication_evidence_router)
    from api.exploratory_replications import router as exploratory_replications_router
    app.include_router(exploratory_replications_router)

    revised_history_routes = tuple(revised_history_router.routes)
    if (
        len(revised_history_routes) != 1
        or revised_history_routes[0].path != "/api/analytics/revised-scenario"
        or revised_history_routes[0].methods != {"GET"}
    ):
        raise RuntimeError("Unexpected revised-history route scope")
    app.include_router(revised_history_router)


    advisory_cache = {"identities": None, "payload": None, "summary": None}
    advisory_cache_lock = Lock()

    def private_advisory_summary(request: Request):
        """Check the user's Storage access and the offline-verified source binding.

        A missing projection must never trigger an archive download. Its pinned
        full-response digest also protects every field on the detailed pages.
        """
        from supabase_private_evidence import (
            PrivateEvidenceError,
            read_verified_bytes_at_path,
        )
        from verified_advisory_summary import (
            AdvisorySummaryError,
            SUMMARY_BYTES,
            SUMMARY_OBJECT_PATH,
            SUMMARY_SHA256,
            validate_summary_bytes,
        )

        try:
            payload = read_verified_bytes_at_path(
                getattr(request.state, "medtek_storage_access_token", None),
                SUMMARY_SHA256,
                SUMMARY_BYTES,
                SUMMARY_OBJECT_PATH,
            )
            return validate_summary_bytes(payload)
        except (PrivateEvidenceError, AdvisorySummaryError) as error:
            raise HTTPException(
                status_code=503,
                detail="Verified research advisory summary unavailable.",
            ) from error

    def evidence_identity(path):
        if path.is_symlink():
            raise OSError("Evidence path must not be a symlink")
        item = path.stat(follow_symlinks=False)
        if not path.is_file():
            raise OSError("Evidence path must be a regular file")
        return (str(path), item.st_dev, item.st_ino, item.st_size,
                item.st_mtime_ns, item.st_ctime_ns)


    @app.get("/api/simulation/capstone/advisory")
    def research_advisory_from_supabase(request: Request):
        """Serve integrity-checked archived research evidence without localhost proxy."""
        import hashlib
        import json
        import re
        from pathlib import Path

        from fastapi.responses import Response
        from services.capstone_results import conditional_advisory_response
        from verified_advisory_summary import SOURCE, SUMMARY_SHA256

        advisory_id = SOURCE["advisory_id"]
        artifact_id = SOURCE["artifact_sha256"]
        if os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower() == "supabase":
            # The private projection is pinned to the complete canonical response.
            # Never fetch or reconstruct the large archived input on hosted reads.
            from fastapi.responses import Response
            from supabase_private_evidence import PrivateEvidenceError, read_verified_bytes_at_path

            try:
                payload = read_verified_bytes_at_path(
                    getattr(request.state, "medtek_storage_access_token", None),
                    SOURCE["full_response_sha256"], PRIVATE_ADVISORY_BYTES,
                    "medtek-private-advisory.json",
                )
                response = json.loads(payload)
                if (not isinstance(response, dict)
                        or response.get("advisory_id") != advisory_id
                        or response.get("official") is not False
                        or response.get("evaluation_status") != "READY"
                        or response.get("evaluation_scope") != "RESEARCH_SCENARIO_ONLY"
                        or response.get("official_approval_status") != "NOT_GRANTED"
                        or response.get("forecast_sha256") != SOURCE["forecast_sha256"]
                        or not isinstance(response.get("scenario_evidence"), dict)
                        or set(response["scenario_evidence"]) != {"CENTRALIZED", "DECENTRALIZED"}):
                    raise ValueError("Invalid private advisory projection")
            except (PrivateEvidenceError, ValueError, TypeError, UnicodeError):
                raise HTTPException(status_code=503, detail="Verified research advisory evidence unavailable.",
                                    headers={"Cache-Control": "no-store"}) from None
            return Response(content=payload, media_type="application/json", headers={"Cache-Control": "no-store"})

        forecast_package = (
            "a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982"
        )
        forecast_hash = SOURCE["forecast_sha256"]
        code_hash = (
            "dcf954aac74f6061e17795cfe168e259256ef6bd342bec0385fd5404ae9796f1"
        )
        input_hash = SOURCE["input_tables_sha256"]
        response_hash = SOURCE["full_response_sha256"]

        root = Path(__file__).resolve().parents[1]
        artifact_path = Path(os.environ.get(
            "MEDTEK_ADVISORY_ARTIFACT_PATH",
            str(root / "archive-cache/sha256" / artifact_id),
        )).expanduser()
        forecast_path = Path(os.environ.get(
            "MEDTEK_ADVISORY_FORECAST_PATH",
            str(root / "backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv"),
        )).expanduser()

        remote_evidence = (
            os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower()
            == "supabase"
        )
        try:
            if remote_evidence:
                # The release builder verifies the original archive and forecast
                # once. Online requests verify its small, pinned projection with
                # the current user's JWT, even before serving a cached response.
                verified_summary = private_advisory_summary(request)
                identities = ("private-summary", SUMMARY_SHA256)
            else:
                identities = (
                    evidence_identity(artifact_path),
                    evidence_identity(forecast_path),
                )
        except (OSError, RuntimeError) as error:
            raise HTTPException(
                status_code=503,
                detail="Verified research advisory evidence unavailable.",
            ) from error
        with advisory_cache_lock:
            if advisory_cache["identities"] == identities and advisory_cache["payload"]:
                return Response(
                    content=advisory_cache["payload"],
                    status_code=200,
                    media_type="application/json",
                    headers={"Cache-Control": "no-store"},
                )

        def canonical(value):
            return json.dumps(
                value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")

        try:
            with engine.connect() as connection:
                rows = connection.execute(
                    text(
                        "SELECT body FROM medtek_research_archive.documents "
                        "WHERE kind = :kind AND id = :id"
                    ),
                    {
                        "kind": "conditional_advisory",
                        "id": advisory_id,
                    },
                ).all()

                artifact_rows = connection.execute(
                    text(
                        "SELECT bytes FROM medtek_research_archive.artifacts "
                        "WHERE id = :id"
                    ),
                    {"id": artifact_id},
                ).all()

            if len(rows) != 1 or len(artifact_rows) != 1:
                raise ValueError("Required archived evidence is unavailable")

            stored = rows[0][0]
            record = json.loads(stored) if isinstance(stored, str) else stored

            if not isinstance(record, dict):
                raise ValueError("Invalid archived advisory")

            if hashlib.sha256(canonical(record)).hexdigest() != advisory_id:
                raise ValueError("Archived document identity mismatch")

            expected = {
                "schema": "SCENARIO_A_CONDITIONAL_ADVISORY_V1",
                "scope": "COSTED476",
                "origin": "VALIDATED_CAPSTONE_COMPARE_NOT_HISTORICAL_RESULTS",
                "forecast_package_id": forecast_package,
                "forecast_sha256": forecast_hash,
                "code_sha256": code_hash,
                "input_tables_artifact": artifact_id,
                "input_tables_sha256": input_hash,
            }

            for field, value in expected.items():
                if record.get(field) != value:
                    raise ValueError("Archived advisory lineage mismatch")

            if record.get("official") is not False:
                raise ValueError("Unexpected official approval state")

            if artifact_rows[0][0] != SOURCE["artifact_bytes"]:
                raise ValueError("Unexpected artifact registration")

            if not remote_evidence and (
                identities[0][3] != SOURCE["artifact_bytes"]
                or sha256_file(artifact_path) != artifact_id
                or evidence_identity(artifact_path) != identities[0]
                or identities[1][3] != SOURCE["forecast_bytes"]
                or sha256_file(forecast_path) != forecast_hash
                or evidence_identity(forecast_path) != identities[1]
            ):
                raise ValueError("Local evidence integrity mismatch")

            response = conditional_advisory_response(
                dict(record, advisory_id=advisory_id)
            )

            if (
                response.get("evaluation_scope") != "RESEARCH_SCENARIO_ONLY"
                or response.get("official_approval_status") != "NOT_GRANTED"
                or response.get("official") is not False
            ):
                raise ValueError("Research scope or approval mismatch")

            payload = canonical(response)

            if hashlib.sha256(payload).hexdigest() != response_hash:
                raise ValueError("Research advisory response mismatch")

            if len(payload) > 16 * 1024 * 1024:
                raise ValueError("Research advisory response exceeds size limit")

            summary = {
                "official": False,
                "evaluation_status": response["evaluation_status"],
                "evaluation_scope": response["evaluation_scope"],
                "official_approval_status": response["official_approval_status"],
                "products": response["products"],
                "scenario_count": len(response["scenario_evidence"]),
                "final_recommendation": response["final_recommendation"],
            }
            summary_payload = canonical(summary)
            if remote_evidence and summary != verified_summary:
                raise ValueError("Private summary differs from the full advisory")

        except Exception as error:
            # Never return confidential artifact contents or internal errors.
            raise HTTPException(
                status_code=503,
                detail="Verified research advisory evidence unavailable.",
            ) from error

        with advisory_cache_lock:
            advisory_cache["identities"] = identities
            advisory_cache["payload"] = payload
            advisory_cache["summary"] = summary_payload

        return Response(
            content=payload,
            status_code=200,
            media_type="application/json",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/simulation/capstone/references")
    def research_references(request: Request):
        from research_references import project
        from verified_advisory_summary import SOURCE

        if os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower() == "supabase":
            from fastapi.responses import Response
            from supabase_private_evidence import PrivateEvidenceError, read_verified_bytes_at_path
            try:
                payload = read_verified_bytes_at_path(
                    getattr(request.state, "medtek_storage_access_token", None),
                    PRIVATE_SOURCE_REFERENCES_SHA256, PRIVATE_SOURCE_REFERENCES_BYTES,
                    "medtek-private-source-references.json",
                )
                data = json.loads(payload)
                if (not isinstance(data, dict) or data.get("advisory") != SOURCE["advisory_id"]
                        or data.get("artifact") != SOURCE["artifact_sha256"]
                        or data.get("inputs") != SOURCE["input_tables_sha256"]
                        or not isinstance(data.get("rows"), list) or not data["rows"]
                        or any(not isinstance(row, dict) or set(row) != {"table", "kind", "item", "value", "unit"}
                               for row in data["rows"])):
                    raise ValueError("Invalid private source reference projection")
            except (PrivateEvidenceError, ValueError, TypeError, UnicodeError):
                raise HTTPException(503, "Verified input references unavailable.",
                                    headers={"Cache-Control": "no-store"}) from None
            return Response(content=payload, media_type="application/json", headers={"Cache-Control": "no-store"})
        research_advisory_from_supabase(request)
        default = Path(__file__).resolve().parents[1] / "archive-cache/sha256" / SOURCE["artifact_sha256"]
        path = Path(os.environ.get("MEDTEK_ADVISORY_ARTIFACT_PATH", default)).expanduser()
        try:
            identity = evidence_identity(path)
            projection = project(path, identity)
            if identity != evidence_identity(path):
                raise ValueError("Input archive changed")
            return projection
        except (OSError, KeyError, ValueError, TypeError, RuntimeError):
            raise HTTPException(503, "Verified input references unavailable.") from None

    @app.get("/api/simulation/capstone/advisory-summary")
    def research_advisory_summary(request: Request):
        # Hosted summaries come from the same verified private response as the
        # detailed pages. No request ever downloads the underlying input archive.
        remote_evidence = (
            os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower()
            == "supabase"
        )
        if remote_evidence:
            from verified_advisory_summary import canonical_bytes
            from fastapi.responses import Response
            full = json.loads(research_advisory_from_supabase(request).body)
            summary = {key: full[key] for key in (
                "official", "evaluation_status", "evaluation_scope",
                "official_approval_status", "products", "final_recommendation",
            )}
            summary["scenario_count"] = len(full["scenario_evidence"])
            return Response(
                content=canonical_bytes(summary),
                status_code=200,
                media_type="application/json",
                headers={"Cache-Control": "no-store"},
            )

        # Local mounted-evidence mode still verifies source files on disk.
        research_advisory_from_supabase(request)
        with advisory_cache_lock:
            payload = advisory_cache["summary"]
        if not payload:
            raise HTTPException(
                status_code=503,
                detail="Verified research advisory summary unavailable.",
            )
        from fastapi.responses import Response
        return Response(
            content=payload,
            status_code=200,
            media_type="application/json",
            headers={"Cache-Control": "no-store"},
        )

    return app


def register_postgres_health(app, engine):
    @app.get("/__test/health")
    def test_health():
        with engine.connect() as connection:
            mode, schema, count = connection.execute(
                text("""
                    SELECT
                        current_setting('transaction_read_only'),
                        current_schema(),
                        (SELECT COUNT(*) FROM forecast_results)
                """)
            ).one()

            if (
                mode != "on"
                or schema != "medtek_migration_v3"
                or count != 38272
            ):
                raise HTTPException(
                    status_code=503,
                    detail="Database safety verification failed.",
                )

            return {
                "status": "READY",
                "database": "postgres",
                "schema": schema,
                "read_only": True,
                "forecast_records": count,
            }

    return app
