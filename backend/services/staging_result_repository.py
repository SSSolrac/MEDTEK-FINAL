from services.staging_settings import StagingError
from services.staging_dss_service import kpi_contract
from services.scenario_repository import canonical

class StagingResultRepository:
    def __init__(self,repo):self.repo=repo
    def validate(self,body):
        canonical(body)
        w=self.repo.get('workload',body['workload_id']);p=self.repo.get('package',body['package_id'])
        self.repo.artifact(p['forecast_artifact'])
        expected=dict(w['references'],demand=w['demand_artifact'],ledger=w['ledger_artifact'])
        if body.get('network_spec_id'):
            from compliance.network_contract import validate
            from services.scenario_repository import identity
            spec,_=validate(self.repo,body['network_spec_id'],body['workload_id'],body.get('network_signoff_ids'))
            if body.get('network_profile_bundle_id')!=identity(spec['profile_refs']) or body.get('network_model_version')!=spec['model_version']:raise StagingError('NETWORK_LINEAGE','Result network profile/version differs.',409)
            expected.update({'network/'+k:v for k,v in spec['profile_refs'].items()})
        if body.get('input_artifacts')!=expected:raise StagingError('LINEAGE_MISMATCH','Consumed input manifest differs from workload.',409)
        for artifact in expected.values():self.repo.artifact(artifact)
        import json
        manifest=json.loads(self.repo.artifact(body['execution_manifest_artifact']).read_text())
        if any(manifest[k]!=body[k] for k in ['code_sha256','environment_sha256']):raise StagingError('LINEAGE_MISMATCH','Code/environment manifest mismatch.',409)
        if w['package_id']!=body['package_id'] or w['reference_bundle_id']!=body['reference_bundle_id'] or w['scope_id']!=body['scope_id']:
            raise StagingError('LINEAGE_MISMATCH','Result/workload lineage mismatch.',409)
        if w.get('scoring_rule_artifact'):
            from services.scenario_governance import scoring_rule_for_workload
            scoring_rule_for_workload(self.repo,w)
        networks=body.get('networks',[])
        if len(networks)!=2 or {x['network'] for x in networks}!={'CENTRALIZED','DECENTRALIZED'}:raise StagingError('RESULT_PAIR','Both network alternatives required.',409)
        for n in networks:
            if n['workload_hash']!=w['demand_workload_hash']:raise StagingError('LINEAGE_MISMATCH','Network demand differs from workload.',409)
            kpi_contract(n['kpis'])
        for artifact in body.get('output_artifacts',{}).values():self.repo.artifact(artifact)
    def get(self,key,package_id=None):
        r=self.repo.get('result',key);self.validate(r)
        if package_id and r['package_id']!=package_id:raise StagingError('LINEAGE_MISMATCH','Result belongs to another scenario.',409)
        return dict(r,result_id=key)
    def for_package(self,key):
        self.repo.get('package',key)
        return [self.get(x['id'],key) for x in self.repo.list('result') if x['package_id']==key]
    def assumptions(self,key):
        r=self.get(key);w=self.repo.get('workload',r['workload_id']);aid=w['references'].get('assumptions')
        from services.scenario_package import frame
        from services.saved_forecast_service import records
        return {'result_id':key,'package_id':r['package_id'],'run_binding':True,'artifact_id':aid,
                'status':'AVAILABLE' if aid else 'UNAVAILABLE','records':records(frame(self.repo.artifact(aid).read_bytes())) if aid else None}
