from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.assumptions_evidence import build_assumptions, configuration_directory
from database.database import get_db
from database.models import SimulationRun

router = APIRouter(prefix="/api", tags=["Assumptions"])


@router.get("/assumptions")
def get_assumptions(
    simulation_run_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
    directory: Path = Depends(configuration_directory),
):
    run = db.get(SimulationRun, simulation_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Simulation run not found.")
    return build_assumptions(db, run, directory)
