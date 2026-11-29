"""Auth-protected wrapper for the read-only Supabase research compatibility API."""
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from api.auth import AuthMiddleware, AuthSettings, SupabaseAuthService, create_auth_router
from medtek_postgres_test_api import create_app as create_research_app


def create_app():
    app = create_research_app()
    auth_service = SupabaseAuthService(AuthSettings.from_env())
    app.state.auth_service = auth_service
    app.include_router(create_auth_router(auth_service))

    @app.get("/healthz", include_in_schema=False)
    def liveness():
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readiness():
        try:
            with app.state.db_engine.connect() as connection:
                mode, schema = connection.execute(
                    text("SELECT current_setting('transaction_read_only'), current_schema()")
                ).one()
            if mode != "on" or schema != "medtek_migration_v3":
                raise RuntimeError("Database safety preflight failed")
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
    app.router.on_shutdown.append(app.state.db_engine.dispose)
    return app
