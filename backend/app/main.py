from fastapi import FastAPI

app = FastAPI(
    title="MedTek Logistics Decision Support System API",
    description=(
        "Backend API for sales forecasting, logistics simulation, "
        "KPI evaluation, and decision-support recommendations."
    ),
    version="0.1.0"
)


@app.get("/")
def root():
    return {
        "system": "MedTek Logistics DSS",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }