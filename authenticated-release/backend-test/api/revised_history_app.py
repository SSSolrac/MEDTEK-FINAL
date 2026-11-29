"""Small, read-only app for local revised-history charts; it does not open the DSS database."""

from fastapi import FastAPI

from api.routes.revised_history import router


app = FastAPI(title="MedTek Revised Historical Scenario API", version="1.0.0")
app.include_router(router)
