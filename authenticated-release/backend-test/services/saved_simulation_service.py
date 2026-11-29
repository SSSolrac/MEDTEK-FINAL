import time,uuid,json,re
from services.scenario_repository import identity,canonical
from services.staging_settings import StagingError
from services.staging_run_context import code_environment
from database.staging_jobs import JobStore

class SavedSimulationService:
    def __init__(self,repo):self.repo=repo;self.jobs=JobStore(repo)
    def validated_workload(self,key,approval_id):
        w=self.repo.get('workload',key)
        if w.get('status')!='VALIDATED':raise StagingError('WORKLOAD_BLOCKED','Workload is not validated.',409)
        p=self.repo.get('package',w['package_id'])
        if w['reference_bundle_id']!=p['reference_bundle_id']:raise StagingError('LINEAGE_MISMATCH','Reference bundle mismatch.',409)
        a=self.repo.get('approval',approval_id)
        if a.get('status')!='APPROVED' or a.get('workload_id')!=key or a.get('package_id')!=w['package_id'] or a.get('reference_bundle_id')!=w['reference_bundle_id']:
            raise StagingError('APPROVAL_PENDING','Approval must bind this exact workload, package and references.',409)
        for role,key in w['references'].items():
            if p['references'].get(role)!=key:raise StagingError('LINEAGE_MISMATCH','Frozen reference mismatch.',409)
            self.repo.artifact(key)
        for role in ['demand_artifact','ledger_artifact']:
            self.repo.artifact(w[role])
        if w.get('schema_version')==2:
            from services.scenario_governance import validate_governed_workload
            validate_governed_workload(self.repo,w,a)
            if w.get('scoring_rule_artifact'):
                from services.scenario_governance import scoring_rule_for_workload
                scoring_rule_for_workload(self.repo,w)
        return w
    def enqueue(self,workload_id,approval_id,seed,idempotency_key,permit_id=None,network_spec_id=None,network_signoff_ids=None):
        if type(seed) is not int or not 0<=seed<=2**32-1:raise StagingError('SEED','Seed must be a uint32 integer.')
        if not re.fullmatch('[A-Za-z0-9_-]{1,100}',idempotency_key):raise StagingError('IDEMPOTENCY_KEY','Invalid idempotency key.')
        if not self.repo.settings.execution_enabled:raise StagingError('EXECUTION_DISABLED','Numerical staging execution is disabled.',503)
        w=self.validated_workload(workload_id,approval_id)
        if w.get('schema_version')==2:
            from services.scenario_execution_contract import validate_permit
            validate_permit(self.repo,permit_id,workload_id,approval_id,seed)
        if network_spec_id:
            from compliance.network_contract import preflight
            preflight(self.repo,network_spec_id,workload_id,network_signoff_ids)
            from services.scenario_execution_contract import validate_network_permit
            validate_network_permit(self.repo,permit_id,network_spec_id,network_signoff_ids)
        elif network_signoff_ids:raise StagingError('NETWORK_SPEC_REQUIRED','Network signoffs require their exact spec.',409)
        env=code_environment()
        request={'workload_id':workload_id,'approval_id':approval_id,'package_id':w['package_id'],'seed':seed,'networks':['CENTRALIZED','DECENTRALIZED'],
                 'code_sha256':env['code_sha256'],'environment_sha256':env['environment_sha256']}
        if permit_id:request['permit_id']=permit_id
        if network_spec_id:request.update(network_spec_id=network_spec_id,network_signoff_ids=network_signoff_ids)
        key=identity(request);alias=identity({'client_key':idempotency_key})
        with self.repo.connection(True) as c:
            prior=c.execute("SELECT body FROM documents WHERE kind='idempotency' AND id=?",(alias,)).fetchone()
            if prior and json.loads(prior[0])['identity']!=key:raise StagingError('IDEMPOTENCY_CONFLICT','Key was used for another request.',409)
            c.execute("INSERT OR IGNORE INTO documents VALUES('idempotency',?,?)",(alias,canonical({'identity':key})))
            old=c.execute('SELECT id FROM jobs WHERE identity=?',(key,)).fetchone()
            if old:job_id=old[0]
            else:
                job_id=uuid.uuid4().hex
                c.execute('INSERT INTO jobs(id,identity,request,status,created) VALUES(?,?,?,?,?)',(job_id,key,canonical(request),'QUEUED',time.time()))
        return self.jobs.get(job_id)
