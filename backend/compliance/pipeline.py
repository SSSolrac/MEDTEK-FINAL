"""Restartable scheduler entrypoint; immutable outputs, explicit blockers, no implicit jobs."""
from pathlib import Path
import json,time,sqlite3
from compliance.marts import MartStore,closing_connection
from compliance.ingestion import Warehouse
from services.scenario_repository import digest,identity,canonical
from services.scenario_package import frame
from services.scenario_workload_service import ScenarioWorkloadService
from services.scenario_policy_contract import ScenarioPolicyContract
from services.staging_settings import StagingError
STAGES=['detect_validate','ingest','clean_transform','warehouse_load','historical_mart','forecast_mart','forecast_refresh','workload','numerical_simulation','kpi_mart','dss_mart']
class Pipeline:
 def __init__(self,repo):
  self.repo=repo;self.root=repo.settings.path('compliance');self.root.mkdir(exist_ok=True);self.marts=MartStore(self.root);self.warehouse=Warehouse(self.root);self.db=self.root/'pipeline.db'
  with closing_connection(self.db) as c:
   c.execute('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,body TEXT NOT NULL,locked INTEGER NOT NULL DEFAULT 0)')
   c.execute('CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL,body TEXT NOT NULL)')
 def get(self,key):
  with closing_connection(self.db) as c:r=c.execute('SELECT body FROM runs WHERE id=?',(key,)).fetchone()
  if not r:raise StagingError('PIPELINE_NOT_FOUND','Unknown pipeline run.',404)
  return json.loads(r[0])
 def _save(self,key,body):
  with closing_connection(self.db) as c:
   c.execute('INSERT INTO events(run_id,body) VALUES(?,?)',(key,canonical(body)))
   c.execute('UPDATE runs SET body=? WHERE id=?',(canonical(body),key))
 def recover(self,key,*,attest_process_stopped=False):
  if not attest_process_stopped:raise StagingError('PIPELINE_RECOVERY','Explicit stopped-process attestation required.',409)
  with closing_connection(self.db) as c:
   c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT body FROM runs WHERE id=?',(key,)).fetchone()
   if not row:raise StagingError('PIPELINE_NOT_FOUND','Unknown run.',404)
   body=json.loads(row[0]);body['recovery_note']='Operator attested previous process stopped; incomplete stage retried idempotently.';c.execute('UPDATE runs SET locked=0,body=? WHERE id=?',(canonical(body),key))
 def run(self,*,package_id,input_path=None,mode='validate',forecast_request=None,simulation_request=None,fail_stage=None):
  if mode not in {'dry-run','validate','run'}:raise StagingError('PIPELINE_MODE','Explicit supported mode required.')
  package=self.repo.get('package',package_id);raw=self.repo.settings.source(Path(input_path)).read_bytes() if input_path else None
  request={'package_id':package_id,'input_hash':digest(raw) if raw is not None else None,'mode':mode,'forecast_request':forecast_request,'simulation_request':simulation_request,'pipeline_version':'COMPLIANCE_V2_DIRECT_READY'};key=identity(request)
  with closing_connection(self.db) as c:
   c.execute('BEGIN IMMEDIATE');c.execute('INSERT OR IGNORE INTO runs(id,body) VALUES(?,?)',(key,canonical(dict(request,run_id=key,stages={},attempts=[]))))
   if c.execute('SELECT locked FROM runs WHERE id=?',(key,)).fetchone()[0]:raise StagingError('PIPELINE_LOCKED','Run is already claimed.',409)
   c.execute('UPDATE runs SET locked=1 WHERE id=?',(key,))
  body=self.get(key);body['attempts'].append({'started_at':time.time(),'mode':mode});self._save(key,body)
  try:
   for stage in STAGES:
    previous=body['stages'].get(stage)
    if previous and previous['status'] in {'COMPLETED','SKIPPED'}:continue
    body['stages'][stage]={'status':'RUNNING'};self._save(key,body)
    try:
     if fail_stage==stage:raise RuntimeError('Injected stage failure')
     result=self._stage(stage,body,package,raw,forecast_request,simulation_request)
     body['stages'][stage]=result;self._save(key,body)
    except Exception as exc:
     if isinstance(exc,StagingError) and stage in {'forecast_refresh','numerical_simulation'}:
      body['stages'][stage]={'status':'BLOCKED','reason':exc.code,'message':str(exc)};self._save(key,body);continue
     body['stages'][stage]={'status':'FAILED','error':type(exc).__name__+': '+str(exc)};body['status']='FAILED';self._save(key,body);return body
   statuses={v['status'] for v in body['stages'].values()};body['status']='BLOCKED' if statuses&{'BLOCKED','PENDING_APPROVAL','PENDING'} else 'COMPLETED';self._save(key,body);return body
  finally:
   with closing_connection(self.db) as c:c.execute('UPDATE runs SET locked=0 WHERE id=?',(key,))
 def _stage(self,stage,body,p,raw,fr,sr):
  mode=body['mode'];package=body['package_id'];stages=body['stages']
  if stage=='detect_validate':
   if raw is None:return {'status':'COMPLETED','input_status':'NO_NEW_TRANSACTIONS','frozen_package':package}
   good,bad=self.warehouse.validate(raw);return {'status':'COMPLETED','accepted_rows':len(good),'quarantined_rows':len(bad),'source_hash':digest(raw)}
  if mode!='run':return {'status':'SKIPPED','reason':'DRY_RUN_NO_PUBLICATION' if mode=='dry-run' else 'VALIDATION_ONLY_NO_EXECUTION'}
  if stage in {'ingest','clean_transform','warehouse_load'}:
   if raw is None:return {'status':'SKIPPED','reason':'NO_NEW_TRANSACTIONS'}
   # Single transaction encompasses raw, validated facts and quarantine; separate stage logs never claim partial commits.
   return dict(self.warehouse.ingest(raw),status='COMPLETED',transaction='RAW_FACTS_QUARANTINE_ATOMIC')
  if stage=='historical_mart':
   rows,sources=self.warehouse.historical()
   if not sources:return {'status':'SKIPPED','reason':'NO_LOADED_HISTORY'}
   adapters=[a['id'] for a in self.repo.list('source_adapter') if a.get('csv_sha256') in sources]
   return {'status':'COMPLETED','publication':self.marts.publish('historical',rows,lineage={'source_hashes':sources,'source_adapter_ids':adapters,'quantity_basis':'EXPLICIT_BASE_UOM','origin':'WAREHOUSE_NORMALIZED_MONTHLY_CSV'})['version']}
  if stage=='forecast_mart':
   rows=frame(self.repo.artifact(p['forecast_artifact']).read_bytes()).astype(object);rows=rows.where(rows.notna(),None).to_dict('records')
   version=self.marts.publish('forecasting',rows,lineage={'source_hashes':[p['forecast_artifact']],'package_id':package,'frozen':True})['version']
   return {'status':'COMPLETED','publication':version}
  if stage=='forecast_refresh':
   if not fr:return {'status':'SKIPPED','reason':'FROZEN_FORECAST_UNCHANGED_REFRESH_NOT_REQUESTED'}
   # Real fitting is an independent October experiment; never replaces frozen package.
   if {'spec_id','authorization_id'}<=set(fr) and set(fr)<={'spec_id','authorization_id','model_for_workload'}:
    from compliance.refresh import run
    return run(self.repo,{k:fr[k] for k in ['spec_id','authorization_id']},self.marts,parent_package_id=package)
   from compliance.jobs import run_forecast_job
   return run_forecast_job(self.repo,fr)
  if stage=='workload':
   if fr:
    refresh=stages['forecast_refresh']
    if refresh['status']!='COMPLETED':return {'status':'BLOCKED','reason':'FORECAST_REFRESH_DEPENDENCY_UNAVAILABLE'}
    model=fr.get('model_for_workload')
    if model not in refresh.get('package_ids',{}):return {'status':'BLOCKED','reason':'EXPLICIT_EXPERIMENTAL_MODEL_REQUIRED','refresh_outputs':refresh.get('publications'),'frozen_package_substitution':False}
    package=refresh['package_ids'][model]
   policy=ScenarioPolicyContract(self.repo).create(package);candidate=ScenarioWorkloadService(self.repo).prepare_candidate(package,policy['policy_id'])
   ledger=frame(self.repo.artifact(candidate['ledger_artifact']).read_bytes());rows=[{'product_id':r['Product_ID'],'week':r['Forecast_Week'],'region':r['Region'],'quantity':r['Regional_Forecast_Qty'],'disposition':r['Candidate_Disposition'],'simulation_eligible':False} for r in ledger.to_dict('records')]
   lineage={'source_hashes':[candidate['ledger_artifact']],'package_id':package,'candidate_id':candidate['candidate_id'],'workload_id':None,'readiness':'PENDING_APPROVAL'}
   ver=self.marts.publish('simulation',rows,lineage=lineage,dependencies={'forecasting':stages['forecast_refresh']['publications'][fr['model_for_workload']] if fr else stages['forecast_mart']['publication']})['version']
   return {'status':'COMPLETED','publication':ver,'candidate_id':candidate['candidate_id'],'package_id':package,'forecast_publication':stages['forecast_refresh']['publications'][fr['model_for_workload']] if fr else stages['forecast_mart']['publication'],'readiness':'CANDIDATE_ONLY'}
  if stage=='numerical_simulation':
   if stages['workload']['status']!='COMPLETED':return {'status':'BLOCKED','reason':'SIMULATION_WORKLOAD_DEPENDENCY_UNAVAILABLE'}
   if not sr:return {'status':'BLOCKED','reason':'NO_APPROVED_WORKLOAD_AND_EXECUTION_PERMIT'}
   if not sr.get('network_spec_id'):return {'status':'BLOCKED','reason':'DIRECT_NETWORK_SPEC_AND_INPUTS_REQUIRED'}
   from services.saved_simulation_service import SavedSimulationService
   w=self.repo.get('workload',sr['workload_id'])
   if w['package_id']!=stages['workload'].get('package_id',package) or w.get('candidate_id')!=stages['workload']['candidate_id']:raise StagingError('PIPELINE_LINEAGE','Request is not this pipeline workload.',409)
   job=SavedSimulationService(self.repo).enqueue(**sr);return {'status':'PENDING' if job['status']!='COMPLETED' else 'COMPLETED','job_id':job['id'],'result_id':job['result_id'],'reason':'DURABLE_WORKER_REQUIRED'}
  if stage in {'kpi_mart','dss_mart'}:
   n=stages['numerical_simulation'];rid=n.get('result_id')
   if not rid and n.get('job_id'):
    from services.saved_simulation_service import SavedSimulationService
    rid=SavedSimulationService(self.repo).jobs.get(n['job_id']).get('result_id')
   if not rid:return {'status':'BLOCKED','reason':'NO_MATCHING_COMPLETED_RESULT'}
   from compliance.publication import publish_result
   return publish_result(self.repo,self.marts,rid,stage,stages)
  raise StagingError('PIPELINE_STAGE','Unknown stage')
