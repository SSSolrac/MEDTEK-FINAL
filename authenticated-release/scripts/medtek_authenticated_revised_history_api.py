"""Auth-protected read-only revised-history API with original-file verification."""
from __future__ import annotations

import hashlib
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1] / "backend-test"
load_dotenv(BACKEND / ".env.auth", override=False)

from fastapi import FastAPI
from api.auth import AuthMiddleware, AuthSettings, SupabaseAuthService, create_auth_router
from api.routes import revised_history

EXPECTED_SOURCE_BYTES = 1_160_481
EXPECTED_SOURCE_SHA256 = "13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_app():
    source = revised_history.SOURCE_FILE
    if (
        not source.is_file()
        or source.stat().st_size != EXPECTED_SOURCE_BYTES
        or _sha256(source) != EXPECTED_SOURCE_SHA256
    ):
        raise RuntimeError("Original revised-history source is unavailable or failed integrity verification.")
    revised_history.build_revised_history(source)

    app = FastAPI(
        title="MedTek Authenticated Revised History API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    auth_service = SupabaseAuthService(AuthSettings.from_env())
    app.include_router(revised_history.router)
    app.include_router(create_auth_router(auth_service))
    app.add_middleware(AuthMiddleware, service=auth_service)
    return app
