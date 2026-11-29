"""Durable staging worker. No forecast stages; disabled by default."""
import argparse,json,time,subprocess,sys,os
from contextlib import contextmanager
from services.scenario_repository import ScenarioRepository,canonical,identity
from services.staging_settings import StagingSettings,StagingError
from services.saved_simulation_service import SavedSimulationService
from services.staging_run_context import RunContext,code_environment,run_bundle
from services.staging_result_repository import StagingResultRepository


@contextmanager
def exclusive_job_lock(path):
    """Hold one byte-range lock using the native primitive on each OS."""
    with path.open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            if os.fstat(lock.fileno()).st_size == 0:
                lock.write(bytes(1))
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            unlock = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            unlock = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        try:
            yield
        finally:
            lock.seek(0)
            unlock()


def check_job(repo,job):
    req=job['request'];service=SavedSimulationService(repo)
    w=service.validated_workload(req['workload_id'],req['approval_id'])
    if w.get('schema_version')==2:
        from services.scenario_execution_contract import validate_permit
        validate_permit(repo,req.get('permit_id'),req['workload_id'],req['approval_id'],req['seed'])
    if req.get('network_spec_id'):
        from compliance.network_contract import preflight
        from services.scenario_execution_contract import validate_network_permit
        preflight(repo,req['network_spec_id'],req['workload_id'],req.get('network_signoff_ids'))
        validate_network_permit(repo,req.get('permit_id'),req['network_spec_id'],req.get('network_signoff_ids'))
    env=code_environment()
    if any(req[k]!=env[k] for k in ['code_sha256','environment_sha256']):raise StagingError('CODE_CHANGED','Queued job code/environment changed.',409)
    return w

def child_execute(repo,job):
    if not repo.settings.execution_enabled or job['status']!='RUNNING':raise StagingError('EXECUTION_DISABLED','An enabled claimed job is required.',503)
    w=check_job(repo,job);r=job['request']
    from services.scenario_execution_contract import validate_permit
    validate_permit(repo,r.get('permit_id'),r['workload_id'],r['approval_id'],r['seed'])
    if not r.get('network_spec_id'):raise StagingError('NETWORK_CONTRACT_REQUIRED','A real numerical child requires the adviser-network spec and signoffs.',409)
    context=RunContext(repo.settings,job['id'],job['attempt'],w['package_id'],r['workload_id'],w['demand_workload_hash'],r['network_spec_id'],tuple(r['network_signoff_ids']))
    payload=run_bundle(repo,w,context,r['seed'])
    folder=repo.settings.path('jobs',job['id'],'attempt_'+str(job['attempt']));folder.mkdir(parents=True,exist_ok=True)
    target=folder/'payload.json'
    with target.open('x') as f:f.write(canonical(payload))

def subprocess_executor(repo,job):
    folder=repo.settings.path('jobs',job['id'],'attempt_'+str(job['attempt']));folder.mkdir(parents=True,exist_ok=False)
    log=folder/'worker.log';start=time.monotonic();service=SavedSimulationService(repo)
    with log.open('x') as f:
        process=subprocess.Popen([sys.executable,'-m','services.staging_worker','--execute-job',job['id']],stdout=f,stderr=subprocess.STDOUT,
                                 cwd=str(__import__('pathlib').Path(__file__).resolve().parents[1]),env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
        try:
            while process.poll() is None:
                service.jobs.heartbeat(job['id'])
                size=sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())
                if time.monotonic()-start>repo.settings.max_job_seconds or size>repo.settings.max_output_bytes:raise StagingError('RESOURCE_LIMIT','Worker runtime/disk limit exceeded.',409)
                time.sleep(.2)
            if process.returncode:raise StagingError('WORKER_FAILED','Worker failed; inspect retained staging log.',409)
        finally:
            if process.poll() is None:process.kill();process.wait()
    return json.loads((folder/'payload.json').read_text())

def perform_one(repo,executor=None):
    if not repo.settings.execution_enabled:raise StagingError('EXECUTION_DISABLED','Execution worker disabled.',503)
    service=SavedSimulationService(repo);job=service.jobs.claim()
    if not job:return None
    try:
        lockpath=repo.settings.path('jobs',job['id'],'.lock');lockpath.parent.mkdir(parents=True,exist_ok=True)
        with exclusive_job_lock(lockpath):
            w=check_job(repo,job);payload=(executor or subprocess_executor)(repo,job)
            body=dict(payload,package_id=w['package_id'],workload_id=job['request']['workload_id'],job_id=job['id'],attempt=job['attempt'],
                      reference_bundle_id=w['reference_bundle_id'],seed=job['request']['seed'],code_sha256=job['request']['code_sha256'],environment_sha256=job['request']['environment_sha256'])
            env=code_environment()
            body['execution_manifest_artifact']=repo.blob(canonical(env).encode())
            body['input_artifacts']=dict(w['references'],demand=w['demand_artifact'],ledger=w['ledger_artifact'])
            if job['request'].get('network_spec_id'):
                spec=repo.get('network_spec',job['request']['network_spec_id'])
                body.update(network_spec_id=job['request']['network_spec_id'],network_signoff_ids=job['request']['network_signoff_ids'],network_model_version=spec['model_version'],network_profile_bundle_id=identity(spec['profile_refs']))
                body['input_artifacts'].update({'network/'+k:v for k,v in spec['profile_refs'].items()})
            body['approval_policy_version']=repo.get('approval',job['request']['approval_id']).get('policy_version')
            body['output_artifacts']={}
            folder=repo.settings.path('jobs',job['id'],'attempt_'+str(job['attempt']))
            if folder.exists():
                for p in sorted(folder.rglob('*')):
                    if p.is_file():body['output_artifacts'][str(p.relative_to(folder))]=repo.blob(p.read_bytes())
            rr=StagingResultRepository(repo);rr.validate(body);key=identity(body)
            # Publish immutable result and job completion in one catalog transaction.
            with repo.connection(True) as c:
                current=c.execute('SELECT status,attempt FROM jobs WHERE id=?',(job['id'],)).fetchone()
                if current[0]!='RUNNING' or current[1]!=job['attempt']:raise StagingError('LEASE_LOST','Worker no longer owns this attempt.',409)
                c.execute("INSERT OR IGNORE INTO documents VALUES('result',?,?)",(key,canonical(body)))
                c.execute("UPDATE jobs SET status='COMPLETED',result_id=?,heartbeat=? WHERE id=?",(key,time.time(),job['id']))
    except Exception as exc:
        code=exc.code if isinstance(exc,StagingError) else 'WORKER_FAILED'
        with repo.connection(True) as c:c.execute("UPDATE jobs SET status='FAILED',error=? WHERE id=? AND status='RUNNING' AND attempt=?",(code,job['id'],job['attempt']))
    return service.jobs.get(job['id'])

def main():
    p=argparse.ArgumentParser();p.add_argument('--once',action='store_true');p.add_argument('--execute-job');a=p.parse_args()
    repo=ScenarioRepository(StagingSettings.from_env())
    if a.execute_job:child_execute(repo,SavedSimulationService(repo).jobs.get(a.execute_job));return
    if not repo.settings.execution_enabled:raise StagingError('EXECUTION_DISABLED','Worker disabled.',503)
    while True:
        SavedSimulationService(repo).jobs.recover(time.time()-60)
        perform_one(repo)
        if a.once:return
        time.sleep(1)
if __name__=='__main__':main()
