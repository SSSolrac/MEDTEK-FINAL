from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from api.routes.simulation import router as simulation_router
from api.routes.recalculation import router as recalculation_router
from api.routes.forecast import router as forecast_router
from api.routes.assumptions import router as assumptions_router
from api.routes.analytics import router as analytics_router
from api.routes.revised_history import router as revised_history_router
from database.database import engine


app = FastAPI(
    title="MedTek DSS API",
    version="0.1.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(simulation_router)
app.include_router(recalculation_router)
app.include_router(forecast_router)
app.include_router(assumptions_router)
app.include_router(analytics_router)
app.include_router(revised_history_router)


@app.get("/api/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(
                text("SELECT 1")
            )

        return {
            "status": "READY",
            "api": "MedTek DSS API",
            "database": "CONNECTED",
        }

    except Exception as exc:
        return {
            "status": "FAILED",
            "api": "MedTek DSS API",
            "database": "DISCONNECTED",
            "error": str(exc),
        }
