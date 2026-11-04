from fastapi import APIRouter,Request,Query
from api.schemas.staging import PackageResponse,ForecastResponse
from services.saved_forecast_service import SavedForecastService
router=APIRouter()
def repo(request:Request):return request.app.state.repo
@router.get('/forecast-scenarios',response_model=list[PackageResponse])
def scenarios(request:Request):
    service=SavedForecastService(repo(request))
    return [service.package(x['id']) for x in repo(request).list('package')]
@router.get('/forecast-scenarios/{package_id}',response_model=PackageResponse)
def package(package_id:str,request:Request):return SavedForecastService(repo(request)).package(package_id)
@router.get('/forecast-scenarios/{package_id}/forecast-options')
def options(package_id:str,request:Request):return SavedForecastService(repo(request)).options(package_id)
@router.get('/forecast-scenarios/{package_id}/forecasts',response_model=ForecastResponse)
def forecasts(package_id:str,request:Request,product:str|None=None,period:int|None=Query(None,ge=1,le=9999),offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=1000),region:str|None=None,assessment_id:str|None=None):
    return SavedForecastService(repo(request)).forecasts(package_id,product,period,offset,limit,region,assessment_id)
@router.get('/forecast-scenarios/{package_id}/products/{product_id}/model')
def model(package_id:str,product_id:str,request:Request):return SavedForecastService(repo(request)).metadata(package_id,product_id)
