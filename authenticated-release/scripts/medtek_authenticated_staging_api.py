"""Auth-protected wrapper for the existing isolated read-only staging API."""
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1] / "backend-test"
load_dotenv(BACKEND / ".env.staging", override=False)
load_dotenv(BACKEND / ".env.auth", override=False)

from api.auth import AuthMiddleware, AuthSettings, SupabaseAuthService, create_auth_router
from api.staging_main import create_app as create_staging_app


def create_app():
    app = create_staging_app()
    auth_service = SupabaseAuthService(AuthSettings.from_env())
    app.include_router(create_auth_router(auth_service))
    app.add_middleware(AuthMiddleware, service=auth_service)
    return app
