"""D15/D17/D18: inherited calculation interfaces and explicit capability states."""
from pathlib import Path
import json
import pandas as pd
from analytics.simulation.kpi import build_kpi_summary
from services.saved_forecast_service import records
from services.scenario_package import frame

CONFIG=Path(__file__).resolve().parents[1]/'config/metric_capabilities.json'

def capabilities():return json.loads(CONFIG.read_text())

def calculate_supported(*,network,events=None,inventory_snapshot=None,cost_summary=None,resource_summary=None):
    from services.staging_dss_service import kpi_contract
    from services.staging_settings import StagingError
    if network not in {'CENTRALIZED','DECENTRALIZED'}:raise StagingError('NETWORK','Unknown logistics alternative.')
    table=build_kpi_summary(pd.DataFrame() if events is None else events,scenario=network,inventory_snapshot=inventory_snapshot,cost_summary=cost_summary,resource_summary=resource_summary)
    return {'network':network,'kpis':kpi_contract(records(table)),'calculation_scope':'PROVIDED_EVIDENCE_ONLY_NO_SIMULATION_EXECUTION'}

def reference_cost_diagnostics(repo,package_id):
    p=repo.get('package',package_id);key=p['references'].get('assumptions')
    register=frame(repo.artifact(key).read_bytes()) if key else pd.DataFrame()
    holding=register[register.Parameter.eq('Holding_Cost_Rate_Annual')] if 'Parameter' in register else pd.DataFrame()
    return {'package_id':package_id,'artifact_id':key,'evidence_scope':'FROZEN_REFERENCE_NOT_COMPLETED_RESULT','strict_tlc':None,'strict_tlc_status':'NOT_READY',
            'holding_rate_reference':records(holding),'holding_rate_action':'NO_AUTOMATIC_APPLICATION',
            'customer_transport_model':'EXISTING_PROVISIONAL_PROXY_REQUIRES_APPROVAL','resource_utilization':None,
            'limitations':['MISSING_UNIT_COST_WEIGHT_OR_OPERATING_COMPONENTS_REMAIN_UNKNOWN','APPROVAL_DOES_NOT_SUPPLY_MISSING_SOURCE_VALUES']}
