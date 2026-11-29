"""Additional direct-network inputs/signoffs, bound separately from frozen package refs."""
import json
from services.staging_settings import StagingError
from services.scenario_package import frame
from compliance.direct_engine import DirectHubSimulation,VERSION

ROLES={'policy','supplier_routes'}

def record_spec(repo,path):
    raw=repo.settings.source(path).read_bytes();spec=json.loads(raw)
    if set(spec)!={'workload_id','package_id','model_version','customer_model','profile_refs'} or spec['model_version']!=VERSION or spec['customer_model']!='EXISTING_GEOGRAPHY_PROXY_V1' or set(spec['profile_refs'])!=ROLES:raise StagingError('NETWORK_SPEC','Exact explicit direct-hub profile contract required.')
    w=repo.get('workload',spec['workload_id'])
    if spec['package_id']!=w['package_id']:raise StagingError('NETWORK_LINEAGE','Network spec workload/package mismatch.',409)
    for artifact in spec['profile_refs'].values():repo.artifact(artifact)
    return repo.put('network_spec',dict(spec,source_artifact=repo.blob(raw)))

def record_signoff(repo,path,*,attest_recorded=False):
    if attest_recorded is not True:raise StagingError('NETWORK_APPROVAL','Existing signoff must be explicitly attested.',409)
    raw=repo.settings.source(path).read_bytes();record=json.loads(raw)
    if set(record)!={'network_spec_id','role','approved_by','status','accepted_model_version'} or record['role'] not in {'DATA_OWNER','ADVISER'} or record['status']!='APPROVED' or record['accepted_model_version']!=VERSION or not isinstance(record['approved_by'],str) or not record['approved_by'].strip():raise StagingError('NETWORK_APPROVAL','Named exact-model scope signoff required.')
    repo.get('network_spec',record['network_spec_id'])
    return repo.put('network_signoff',dict(record,source_artifact=repo.blob(raw)))

def validate(repo,spec_id,workload_id,signoff_ids):
    spec=repo.get('network_spec',spec_id);repo.artifact(spec['source_artifact']);w=repo.get('workload',workload_id)
    if spec['workload_id']!=workload_id or spec['package_id']!=w['package_id'] or spec['model_version']!=VERSION:raise StagingError('NETWORK_LINEAGE','Direct network is bound to another workload/model.',409)
    if not isinstance(signoff_ids,list) or len(signoff_ids)!=2:raise StagingError('NETWORK_APPROVAL','Data owner and adviser network signoffs required.',409)
    roles=[]
    for key in signoff_ids:
        s=repo.get('network_signoff',key);raw=json.loads(repo.artifact(s['source_artifact']).read_text())
        if any(s.get(k)!=raw.get(k) for k in raw) or s['network_spec_id']!=spec_id or s['status']!='APPROVED' or s['accepted_model_version']!=VERSION:raise StagingError('NETWORK_APPROVAL','Network signoff identity mismatch.',409)
        roles.append(s['role'])
    if set(roles)!={'DATA_OWNER','ADVISER'}:raise StagingError('NETWORK_APPROVAL','Both independent recorded roles required.',409)
    refs={k:frame(repo.artifact(v).read_bytes()) for k,v in spec['profile_refs'].items()}
    return spec,refs

def _preflight(repo,spec_id,workload_id,signoff_ids):
    spec,refs=validate(repo,spec_id,workload_id,signoff_ids);w=repo.get('workload',workload_id)
    demand=frame(repo.artifact(w['demand_artifact']).read_bytes());mapping=frame(repo.artifact(w['references']['hub_map']).read_bytes());leads=frame(repo.artifact(w['references']['lead_times']).read_bytes())
    demand,_=split_demand(demand)
    evidence=frame(repo.artifact(w['references']['base_uom_evidence']).read_bytes())
    required_products=set(demand.Product_ID.astype(str))
    for product in required_products:
        rows=evidence[evidence.Product_ID.astype(str).eq(product)]
        if len(rows)!=1:raise StagingError('NETWORK_UOM','Unique source base-unit evidence required.',409)
        units=json.loads(rows.iloc[0]['Selected_2025_Base_UOMs'])
        policies=refs['policy'][refs['policy'].Product_ID.astype(str).eq(product)]
        if len(units)!=1 or set(policies.Base_UOM)!={units[0]}:raise StagingError('NETWORK_UOM','Direct stock quantities must use exact approved forecast base units.',409)
    for network in ['CENTRALIZED','DECENTRALIZED']:
        # Constructor validates all quantities/edges/opening coverage; never schedules or runs.
        DirectHubSimulation(scenario=network,demand=demand,inventory_policy=refs['policy'],hub_region_map=mapping,client_lead_time_rules=leads,supplier_routes=refs['supplier_routes'])
    return spec,refs

def readiness(repo,package_id):
    repo.get('package',package_id)
    specs=[s['id'] for s in repo.list('network_spec') if s['package_id']==package_id]
    return {'package_id':package_id,'model_version':VERSION,'software_status':'IMPLEMENTED','execution_enabled':repo.settings.execution_enabled,
       'configured_spec_ids':specs,'numerical_readiness':'BLOCKED','reason':'EXPLICIT_WORKLOAD_NETWORK_SPEC_SIGNOFFS_AND_EXECUTION_PERMIT_REQUIRED',
       'required_profile_roles':sorted(ROLES),'legacy_refs_reinterpreted':False,'unknown_costs':None}


def split_demand(ledger):
    from services.scenario_coverage import flag
    import numpy as np
    flags=ledger.Simulation_Eligible_Flag.map(flag)
    if flags.isna().any():raise StagingError('NETWORK_SCOPE_FLAG','Explicit boolean admission flags required.',409)
    q=ledger.Regional_Forecast_Qty
    if not np.isfinite(q).all() or q.lt(0).any():raise StagingError('NETWORK_QUANTITY','Invalid full-ledger quantities.',409)
    admitted=ledger[flags.eq(True)].copy()
    if admitted.empty:raise StagingError('NETWORK_SCOPE_EMPTY','No admitted demand.',409)
    return admitted,{'source_quantity':float(q.sum()),'admitted_quantity':float(admitted.Regional_Forecast_Qty.sum()),
        'excluded_or_held_quantity':float(ledger.loc[flags.eq(False),'Regional_Forecast_Qty'].sum()),'source_rows':len(ledger),'admitted_rows':len(admitted),
        'full_ledger_preserved':True,'geographic_renormalization':False}


def preflight(repo,spec_id,workload_id,signoff_ids):
    try:return _preflight(repo,spec_id,workload_id,signoff_ids)
    except StagingError:raise
    except (ValueError,KeyError,TypeError,AttributeError) as exc:
        raise StagingError('DIRECT_NETWORK_INPUTS_BLOCKED','Explicit direct-network inputs are incomplete or invalid.',409,{'cause':str(exc)}) from exc
