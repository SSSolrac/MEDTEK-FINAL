from fastapi import APIRouter,Request
from fastapi.responses import FileResponse
router=APIRouter()
@router.get('/artifacts/{artifact_id}')
def artifact(artifact_id:str,request:Request):return FileResponse(request.app.state.repo.artifact(artifact_id),filename=artifact_id,media_type='application/octet-stream')
