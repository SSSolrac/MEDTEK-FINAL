"""D22 administrative authorization binding. No execution enabled by this code."""
import json,time
from services.staging_run_context import code_environment
from services.staging_settings import StagingError


def record_permit(repo,path,*,attest_authorized=False):
    if attest_authorized is not True:raise StagingError('EXECUTION_AUTHORIZATION_REQUIRED','An existing explicit run authorization must be attested.',409)
    raw=repo.settings.source(path).read_bytes()
    try:d=json.loads(raw)
    except ValueError as exc:raise StagingError('PERMIT_SCHEMA','Execution authorization must be JSON.') from exc
    fields={'workload_id','approval_id','code_sha256','environment_sha256','seed','networks','authorized_by','expires_at','evidence_artifact_ids'}
    if set(d) not in [fields,fields|{'network_spec_id','network_signoff_ids'}] or not isinstance(d['authorized_by'],str) or not d['authorized_by'].strip() or not isinstance(d['evidence_artifact_ids'],list) or not d['evidence_artifact_ids']:
        raise StagingError('PERMIT_SCHEMA','Execution authorization evidence and named authorizer are required.')
    # Validate exactly the source-owned fields before recording the immutable document.
    _validate(repo,d,d['workload_id'],d['approval_id'],d['seed'])
    if d.get('network_spec_id'):
        from compliance.network_contract import preflight
        preflight(repo,d['network_spec_id'],d['workload_id'],d['network_signoff_ids'])
    for a in d['evidence_artifact_ids']:repo.artifact(a)
    return repo.put('execution_permit',dict(d,source_artifact=repo.blob(raw)))


def _validate(repo,p,workload_id,approval_id,seed):
    from services.saved_simulation_service import SavedSimulationService
    w=SavedSimulationService(repo).validated_workload(workload_id,approval_id)
    if w.get('schema_version')!=2:raise StagingError('WORKLOAD_CONTRACT','Numerical execution requires the governed version2 workload contract.',409)
    env=code_environment()
    if type(seed) is not int or not 0<=seed<=2**32-1 or type(p.get('seed')) is not int or p.get('seed')!=seed:
        raise StagingError('PERMIT_SEED','Execution authorization must bind an exact uint32 seed.',409)
    if p.get('workload_id')!=workload_id or p.get('approval_id')!=approval_id or p.get('networks')!=['CENTRALIZED','DECENTRALIZED']:
        raise StagingError('PERMIT_BINDING','Authorization scope/topology differs from the request.',409)
    if any(p.get(k)!=env[k] for k in ['code_sha256','environment_sha256']):raise StagingError('PERMIT_CODE_CHANGED','Authorization code/environment changed.',409)
    expires=p.get('expires_at')
    if isinstance(expires,bool) or not isinstance(expires,(float,int)) or not __import__('math').isfinite(expires) or expires<=time.time():
        raise StagingError('PERMIT_EXPIRED','A finite future expiry is required.',409)
    return w


def validate_permit(repo,key,workload_id,approval_id,seed):
    if not key:raise StagingError('EXECUTION_AUTHORIZATION_REQUIRED','An explicit, hash-bound numerical execution permit is required.',409)
    p=repo.get('execution_permit',key)
    repo.artifact(p['source_artifact'])
    for a in p['evidence_artifact_ids']:repo.artifact(a)
    return _validate(repo,p,workload_id,approval_id,seed)


def validate_network_permit(repo,permit_id,spec_id,signoff_ids):
    if not permit_id:raise StagingError('EXECUTION_AUTHORIZATION_REQUIRED','Direct network requires an exact execution permit.',409)
    permit=repo.get('execution_permit',permit_id)
    if permit.get('network_spec_id')!=spec_id or permit.get('network_signoff_ids')!=signoff_ids:
        raise StagingError('NETWORK_PERMIT_BINDING','Execution permit does not authorize this network spec/signoffs.',409)
