"""Administrative, source-bound isolated October forecast-job adapter."""
from pathlib import Path
import json
from services.scenario_repository import identity
from services.staging_settings import StagingError

def run_forecast_job(repo,request):
 if set(request)!={'job_spec_id','authorization_id'}:raise StagingError('FORECAST_JOB','Explicit spec and authorization required.')
 spec=repo.get('october_job_spec',request['job_spec_id']);auth=repo.get('october_authorization',request['authorization_id'])
 if auth.get('status')!='AUTHORIZED' or auth.get('job_spec_id')!=request['job_spec_id'] or not auth.get('authorized_by'):raise StagingError('FORECAST_AUTHORIZATION','Exact recorded experiment authorization required.',409)
 repo.artifact(auth['source_artifact'])
 from compliance.october import evaluate
 rows=json.loads(repo.artifact(spec['transactions_artifact']).read_text())
 result=evaluate(rows,year=spec['year'],source_hashes=spec['source_hashes'],evidence=spec['evidence'],config=spec['config'])
 key=repo.put('october_evaluation',result)
 return {'status':'COMPLETED' if result['status']=='EVALUATED' else 'BLOCKED','evaluation_id':key,'readiness':result['status'],'reason':result.get('blockers')}

def record_job(repo,spec_path,authorization_path,*,attest_recorded=False):
 """Import already supplied experiment spec and authorization; never generate approvals."""
 if attest_recorded is not True:raise StagingError('FORECAST_AUTHORIZATION','Attestation of existing authorization required.',409)
 spec_raw=repo.settings.source(Path(spec_path)).read_bytes();spec=json.loads(spec_raw)
 fields={'transactions_artifact','year','source_hashes','evidence','config'}
 if set(spec)!=fields:raise StagingError('FORECAST_JOB','Exact isolated October spec contract required.')
 repo.artifact(spec['transactions_artifact'])
 for source in spec['source_hashes']:repo.artifact(source)
 # Validate contract/evidence without fitting. No actual fit at registration.
 from compliance.october import evaluate
 rows=json.loads(repo.artifact(spec['transactions_artifact']).read_text())
 evaluate(rows,year=spec['year'],source_hashes=spec['source_hashes'],evidence={},config=spec['config'])
 sid=repo.put('october_job_spec',spec)
 raw=repo.settings.source(Path(authorization_path)).read_bytes();auth=json.loads(raw)
 if set(auth)!={'job_spec_id','authorized_by','status','purpose'} or auth['status']!='AUTHORIZED' or auth['job_spec_id']!=sid or not isinstance(auth['authorized_by'],str) or not auth['authorized_by'].strip() or auth['purpose']!='ISOLATED_OCTOBER_VALIDATION':raise StagingError('FORECAST_AUTHORIZATION','Source authorization differs from exact experiment spec.',409)
 return {'job_spec_id':sid,'authorization_id':repo.put('october_authorization',dict(auth,source_artifact=repo.blob(raw))),'spec_source_artifact':repo.blob(spec_raw)}
