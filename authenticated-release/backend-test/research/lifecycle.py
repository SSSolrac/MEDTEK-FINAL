"""Non-executing worker/result/mart bindings. Existing D22 guards remain mandatory."""
from governed.adapter import identity,frame_hash
from governed.service import Adapter,PACKAGE,fingerprint,environment
from governed.handoff import make_plan
from research.assumptions import register
from research.kpis import VERSION
from research.evidence import status
from research.governance import prepare_permit

def prepare(repo,scope,seed,variant):
 plan=make_plan(repo,scope,seed,variant);pair=[Adapter(PACKAGE).load(n,scope,variant) for n in ['CENTRALIZED','DECENTRALIZED']]
 permit=prepare_permit(plan,register()['profile_id'],plan['cost_boundary_sha256'],[])
 package=dict(schema='RESEARCH_EXECUTION_PREPARATION_V1',plan_id=plan['plan_id'],permit_proposal=permit,input_frame_hashes={t.config['network']:{k:frame_hash(v) for k,v in t.frames.items()} for t in pair},demand_hash=plan['engine_demand_sha256'],forecast_evidence=status('A'),kpi_contract_version=VERSION,worker_contract=dict(engine='governed.engine_bridge.PairedExperimentEngine',projection='governed.handoff.runtime_projection',metric_assembler='governed.metrics.compute',result_origin='CAPSTONE_EXPERIMENT_MODELED_NOT_OBSERVED',must_validate=['D22_PERMIT','NETWORK_SIGNOFFS','EIGHT_DECISIONS','ADAPTER_BINDING','CODE_ENVIRONMENT','QUANTITY_CONSERVATION','RESULT_HASH','KPI_BOUNDARY'],activation='DISABLED'),mart_contract=dict(kpi_status_mapping={'READY_MODELED':'READY','PARTIAL_COST_ONLY':'PROVISIONAL','UNAVAILABLE':'UNAVAILABLE'},required_lineage=['package_id','workload_id','result_id','profile_id','permit_id','forecast_sha256','engine_demand_sha256','kpi_contract_version','cost_boundary_sha256','evidence_origin'],fixture_publication='DENIED_BUSINESS_MART_NAMESPACE',old_results='DENIED_FORECAST_WORKLOAD_MISMATCH'),technical_readiness=dict(structure=True,units=True,conservation=True,matched_network_demand=True,flow_prerequisites=True,complete_bounded_cost_prerequisites=scope=='COSTED476',assumption_approval=False,worker_activation=False),state='PREPARED_NOT_AUTHORIZED',execution_ready=False,no_engine_constructed=True,company_results=None)
 key=repo.put('research_preparation',package);return dict(package,preparation_id=key)

def validate_result_binding(result,prepared):
 # Future worker must produce these exact bindings; this validates, never publishes or executes.
 if result.get('execution_class')!='CAPSTONE_EXPERIMENT' or result.get('evidence_origin')!='CAPSTONE_EXPERIMENT_MODELED_NOT_OBSERVED':raise ValueError('RESULT_ORIGIN_MISMATCH')
 permit=prepared['permit_proposal']
 expected={'forecast_sha256':permit['forecast_sha256'],'workload_hash':permit['workload_hash'],'assumption_profile_version':permit['assumption_profile_version'],'cost_boundary':permit['cost_boundary'],'kpi_contract_version':permit['kpi_contract_version'],'execution_identity':permit['execution_identity'],'network_configuration_versions':permit['network_configuration_versions']}
 if any(result.get(k)!=v for k,v in expected.items()):raise ValueError('RESULT_EXACT_BINDING_MISMATCH')
 if not result.get('permit_id') or not result.get('validated_authorization_evidence'):raise ValueError('RESULT_REQUIRES_EXISTING_D22_AUTHORIZATION_VALIDATION')
 return dict(status='STRUCTURAL_BINDING_ONLY_NOT_AUTHORIZATION_OR_PUBLICATION',execution_allowed=False)
