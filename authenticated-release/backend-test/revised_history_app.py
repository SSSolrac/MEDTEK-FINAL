"""Loopback-only read service for the verified revised-history artifact."""

from fastapi import FastAPI

from api.routes.revised_history import router

app = FastAPI(
    title="MedTek Revised History Read Service",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(router)
