"""Auth-protected wrapper for the read-only Supabase research compatibility API."""
import logging
import secrets
from time import perf_counter

from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from fastapi.responses import JSONResponse

from api.auth import AuthMiddleware, AuthSettings, SupabaseAuthService, create_auth_router
from medtek_postgres_test_api import create_app as create_research_app
from performance_metrics import request_id_context


def create_app():
    app = create_research_app()
    auth_service = SupabaseAuthService(AuthSettings.from_env())
    return secure_api(app, auth_service, postgres_ready)


def postgres_ready(connection):
    mode, schema = connection.execute(
        text("SELECT current_setting('transaction_read_only'), current_schema()")
    ).one()
    if mode != "on" or schema != "medtek_migration_v3":
        raise RuntimeError("Database safety preflight failed")


def secure_api(app, auth_service, check_ready):
    app.state.auth_service = auth_service
    app.include_router(create_auth_router(auth_service))

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(request, error):
        # Keep failures explicit and machine-readable without exposing DB details.
        import logging
        original = getattr(error, 'orig', None)
        logging.getLogger('uvicorn.error').warning('Database request failed: %s; SQLSTATE=%s', type(error).__name__, getattr(original, 'sqlstate', None))
        return JSONResponse(status_code=503, content={
            "detail": "Research database temporarily unavailable. Retry shortly; no analytical values have been substituted."
        }, headers={"Cache-Control": "no-store", "Retry-After": "5"})

    @app.get("/healthz", include_in_schema=False)
    @app.get("/api/healthz", include_in_schema=False)
    def liveness():
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    @app.get("/api/readyz", include_in_schema=False)
    def readiness():
        try:
            with app.state.db_engine.connect() as connection:
                check_ready(connection)
        except Exception:
            raise HTTPException(status_code=503, detail="Service is not ready.") from None
        return {"status": "ready"}

    app.add_middleware(AuthMiddleware, service=auth_service)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(auth_service.settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "HEAD", "OPTIONS", "POST"],
        allow_headers=["Accept", "Content-Type"],
    )

    @app.middleware("http")
    async def request_performance_metrics(request, call_next):
        request_id = secrets.token_hex(8)
        context_token = request_id_context.set(request_id)
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (perf_counter() - started) * 1000
            logging.getLogger("medtek.performance").warning(
                "api_request request_id=%s method=%s status=500 duration_ms=%.1f",
                request_id,
                request.method,
                elapsed_ms,
            )
            raise
        finally:
            request_id_context.reset(context_token)

        elapsed_ms = (perf_counter() - started) * 1000
        route = request.scope.get("route")
        route_name = getattr(route, "path", "unmatched")
        response.headers["X-Request-ID"] = request_id
        response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.1f}"
        logging.getLogger("medtek.performance").info(
            "api_request request_id=%s method=%s route=%s status=%d duration_ms=%.1f",
            request_id,
            request.method,
            route_name,
            response.status_code,
            elapsed_ms,
        )
        return response

    app.router.on_shutdown.append(app.state.db_engine.dispose)
    return app
