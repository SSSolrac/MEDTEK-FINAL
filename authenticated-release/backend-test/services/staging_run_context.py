from dataclasses import dataclass
from pathlib import Path
import importlib.metadata,sys
from services.scenario_repository import identity,digest
from services.staging_settings import clean_path,StagingError

def code_environment():
    root=Path(__file__).resolve().parents[1]
    code={str(p.relative_to(root)):digest(p.read_bytes()) for p in sorted(root.rglob('*.py')) if '__pycache__' not in p.parts and 'tests' not in p.parts}
    env={'python':sys.version,'packages':dict(sorted((d.metadata['Name'],d.version) for d in importlib.metadata.distributions() if d.metadata['Name']))}
    return {'code_sha256':identity(code),'environment_sha256':identity(env),'code_files':code,'environment':env}

@dataclass(frozen=True)
class RunContext:
    settings: object
    job_id: str
    attempt: int
    package_id: str
    workload_id: str
    workload_hash: str
    network_spec_id: str | None = None
    network_signoff_ids: tuple = ()
    def output(self,network):
        if network not in {'CENTRALIZED','DECENTRALIZED'}:raise StagingError('NETWORK','Unsupported topology.')
        p=self.settings.path('jobs',self.job_id,'attempt_'+str(self.attempt),network.lower())
        p.mkdir(parents=True,exist_ok=False)
        return p

def run_bundle(repo,workload,context,seed):
    """Numerical adapter for future authorized work only; tests mock run_one."""
    from services.scenario_package import frame
    from analytics.simulation.runner import run_one,demand_workload_hash
    from services.scenario_preflight import preflight
    refs={k:frame(repo.artifact(v).read_bytes()) for k,v in workload['references'].items()}
    demand=frame(repo.artifact(workload['demand_artifact']).read_bytes())
    pf=preflight(demand,refs,approval_status='APPROVED')
    if not pf['execution_ready']:raise StagingError('PREFLIGHT_BLOCKED','Frozen workload fails execution preflight.',409,pf)
    wh=demand_workload_hash(demand)
    if wh!=context.workload_hash:raise StagingError('WORKLOAD_CHANGED','Normalized demand hash mismatch.',409)
    needed={'policy','hub_map','lead_times','master','satellite_policy','routes','operating_costs','assumptions','inbound','two_go_rates','two_go_land_map','two_go_port_map','shipping_weights'}
    if not needed.issubset(refs):raise StagingError('REFERENCES_UNAVAILABLE','Complete explicit runner bundle is required.',409)
    direct_refs=None
    flow_demand=demand
    accounting=None
    if context.network_spec_id:
        from compliance.network_contract import preflight as network_preflight
        direct_spec,direct_refs=network_preflight(repo,context.network_spec_id,context.workload_id,list(context.network_signoff_ids))
        from compliance.network_contract import split_demand
        flow_demand,accounting=split_demand(demand)
    results=[]
    for network in ['CENTRALIZED','DECENTRALIZED']:
        results.append(run_one(context=context,scenario=network,demand=flow_demand,policy=direct_refs['policy'] if direct_refs else refs['policy'],hub_map=refs['hub_map'],
            client_lead_time_rules=refs['lead_times'],product_master=refs['master'],route_master=refs['routes'],operating_cost_reference=refs['operating_costs'],
            assumption_register=refs['assumptions'],inbound_cost_reference=refs['inbound'],two_go_rates=refs['two_go_rates'],two_go_land_map=refs['two_go_land_map'],
            two_go_port_cluster_map=refs['two_go_port_map'],shipping_weights=refs['shipping_weights'],allow_provisional_customer_transport=False,random_seed=seed,workload_hash=wh,**({'supplier_routes':direct_refs['supplier_routes']} if direct_refs else {})))
    from services.staging_dss_service import result_payload
    payload=result_payload(results,workload,assumption_register=None if direct_refs else refs.get('assumptions'))
    if direct_refs:payload.update(network_spec_id=context.network_spec_id,network_signoff_ids=list(context.network_signoff_ids),network_model_version='ADVISER_DIRECT_HUB_V1',network_profile_bundle_id=identity(direct_spec['profile_refs']),demand_accounting=accounting)
    return payload
