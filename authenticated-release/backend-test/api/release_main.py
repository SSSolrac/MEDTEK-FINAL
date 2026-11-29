"""Unified read-only presentation API; original routers and contracts stay intact."""
from dataclasses import replace
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from api.main import app as legacy
from api.staging_main import create_app as staging_app
from services.staging_settings import StagingError, StagingSettings
from api.auth import AuthMiddleware, AuthSettings, SupabaseAuthService, create_auth_router

def create_app(settings=None, auth_service=None):
    settings = replace(settings or StagingSettings.from_env(), execution_enabled=False)
    saved = staging_app(settings)
    auth_service = auth_service or SupabaseAuthService(AuthSettings.from_env())
    app = FastAPI(
        title="MedTek DSS Research Release",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.repo = saved.state.repo
    app.state.auth_service = auth_service
    app.include_router(legacy.router)
    app.include_router(saved.router)
    app.include_router(create_auth_router(auth_service))
    @app.exception_handler(StagingError)
    async def staging_error(request: Request, exc: StagingError):
        return JSONResponse(status_code=exc.status, content={"detail": {"code":exc.code,"message":str(exc),"details":exc.details}})
    @app.middleware("http")
    async def read_only(request: Request, call_next):
        auth_mutations = {
            "/api/auth/login",
            "/api/auth/signup",
            "/api/auth/logout",
        }
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path not in auth_mutations:
            return JSONResponse(status_code=403, content={"detail":{"code":"RELEASE_READ_ONLY","message":"The presentation release reads archived evidence; numerical execution and changes are disabled."}})
        return await call_next(request)
    app.add_middleware(AuthMiddleware, service=auth_service)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(auth_service.settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "HEAD", "OPTIONS", "POST"],
        allow_headers=["Accept", "Content-Type"],
    )
    return app
