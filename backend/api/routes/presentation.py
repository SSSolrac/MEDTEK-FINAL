from fastapi import APIRouter,Request,Query
from compliance.presentation import Presentation
router=APIRouter(prefix='/ui')
@router.get('/config')
def config(request:Request):return Presentation(request.app.state.repo).setup()
@router.get('/historical')
def historical(request:Request,year:int=Query(2025,ge=2021,le=2025),product:str|None=None,region:str|None=None,category:str|None=None):return Presentation(request.app.state.repo).historical(year,product,region,category)
@router.get('/forecasts/{package_id}')
def forecast(package_id:str,request:Request,product:str|None=None):return Presentation(request.app.state.repo).forecast(package_id,product)
@router.get('/simulation/{package_id}')
def simulation(package_id:str,request:Request):return Presentation(request.app.state.repo).simulation(package_id)
@router.get('/automation/{package_id}')
def automation(package_id:str,request:Request):return Presentation(request.app.state.repo).automation(package_id)
