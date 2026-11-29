"""Independent staging ASGI factory. No production routers/DB imports."""
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from services.staging_settings import StagingSettings,StagingError
from services.scenario_repository import ScenarioRepository
from api.routes import staging_scenarios,staging_coverage,staging_simulation,staging_dss,staging_comparison,staging_artifacts,staging_governance

def create_app(settings=None):
    settings=settings or StagingSettings.from_env();repo=ScenarioRepository(settings)
    app=FastAPI(title='MedTek Isolated Staging DSS',version='1.0.0')
    app.state.repo=repo
    app.add_middleware(CORSMiddleware,allow_origins=list(settings.origins),allow_methods=['GET','POST'],allow_headers=['Content-Type'],allow_credentials=False)
    @app.exception_handler(StagingError)
    async def error(request:Request,exc:StagingError):
        return JSONResponse(status_code=exc.status,content={'detail':{'code':exc.code,'message':str(exc),'details':exc.details}})
    @app.get('/api/staging/v1/health')
    def health():
        with repo.connection() as c:c.execute('SELECT 1')
        return {'api_status':'READY','database':'CONNECTED','execution_enabled':settings.execution_enabled,'official_selection_status':'PENDING','data_readiness':'PACKAGE_SPECIFIC','validator_version':'SAVED_FORECAST_V1'}
    for module in [staging_scenarios,staging_coverage,staging_simulation,staging_dss,staging_comparison,staging_artifacts,staging_governance]:
        app.include_router(module.router,prefix='/api/staging/v1')
    from api.routes import compliance,presentation
    app.include_router(compliance.router,prefix='/api/staging/v1')
    app.include_router(presentation.router,prefix='/api/staging/v1')
    from api.routes import whatif
    app.include_router(whatif.router,prefix="/api/staging/v1")
    from api.routes import governed
    app.include_router(governed.router,prefix='/api/staging/v1')
    from api.routes import research
    app.include_router(research.router,prefix='/api/staging/v1')
    return app
