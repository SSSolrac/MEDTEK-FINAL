"""Explicit prepared-source workflow. Paths and persistence target are server-owned."""
import os

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictBool

from services.recalculation_service import RecalculationService, WorkspaceBusy, WorkspaceNotFound
from services.source_validation import SourceValidationError

router = APIRouter(prefix='/api/recalculations', tags=['Recalculation'])
service = RecalculationService()


def get_recalculation_service():
    return service


def invoke(function, *args):
    try:
        return function(*args)
    except WorkspaceNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except WorkspaceBusy as exc:
        raise HTTPException(409, str(exc)) from None
    except SourceValidationError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception:
        raise HTTPException(500, 'The workflow operation could not complete. No production activation was performed.') from None


class RunRequest(BaseModel):
    seed: int = Field(default=42, ge=0, le=2**32 - 1, strict=True)


@router.post('/workspaces', status_code=201)
def create_workspace(workflow: RecalculationService = Depends(get_recalculation_service)):
    return invoke(workflow.create)


@router.post('/{run_token}/sources/{dataset_id}', status_code=201)
def upload_source(run_token: str, dataset_id: str, file: UploadFile = File(...),
                  workflow: RecalculationService = Depends(get_recalculation_service)):
    return invoke(workflow.stage, run_token, dataset_id, file.filename, file.file)


@router.post('/{run_token}/validate')
def validate(run_token: str, workflow: RecalculationService = Depends(get_recalculation_service)):
    return invoke(workflow.validate, run_token)


@router.post('/{run_token}/run', status_code=202)
def run(run_token: str, request: RunRequest, tasks: BackgroundTasks,
        workflow: RecalculationService = Depends(get_recalculation_service)):
    result = invoke(workflow.reserve, run_token, request.seed)
    tasks.add_task(workflow.execute, run_token)
    return result


@router.get('/{run_token}')
def status(run_token: str, workflow: RecalculationService = Depends(get_recalculation_service)):
    return invoke(workflow.result, run_token)


@router.get('/{run_token}/artifacts/{artifact_id}')
def artifact(run_token: str, artifact_id: str, workflow: RecalculationService = Depends(get_recalculation_service)):
    path = invoke(workflow.artifact, run_token, artifact_id)
    return FileResponse(path, filename=path.name)


class PersistRequest(BaseModel):
    confirm_production: StrictBool = False


@router.post('/{run_token}/persist')
def persist(run_token: str, request: PersistRequest, workflow: RecalculationService = Depends(get_recalculation_service)):
    destination = os.getenv('MEDTEK_ACTIVATION_DATABASE')
    if not destination:
        raise HTTPException(503, 'Explicit persistence is disabled; an administrator must configure an allowed offline copy database.')
    from database.import_manifest import PRODUCTION_DATABASE
    from pathlib import Path
    is_production = Path(destination).resolve() == PRODUCTION_DATABASE.resolve()
    if is_production and (os.getenv('MEDTEK_ALLOW_PRODUCTION_ACTIVATION') != '1' or not request.confirm_production):
        raise HTTPException(403, 'Production activation requires server enablement and explicit confirmation; calculation alone never persists.')
    try:
        return workflow.persist(run_token, destination, confirm_production=is_production and request.confirm_production)
    except WorkspaceNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except WorkspaceBusy as exc:
        raise HTTPException(409, str(exc)) from None
    except (SourceValidationError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception:
        raise HTTPException(500, 'Activation could not complete; the unpublished staging copy is discarded.') from None
