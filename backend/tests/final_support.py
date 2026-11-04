"""Disposable governance documents, explicitly synthetic and never live signoffs."""
import json,time
from unittest.mock import patch
from services.scenario_policy_contract import ScenarioPolicyContract
from services.scenario_workload_service import ScenarioWorkloadService
from services.scenario_governance import ScenarioGovernance
from services.scenario_execution_contract import record_permit
from services.staging_run_context import code_environment

def candidate(case,package=None):
    package=package or case.a
    p=ScenarioPolicyContract(case.repo).create(package)
    c=ScenarioWorkloadService(case.repo).prepare_candidate(package,p['policy_id'])
    return p,c

def scope_request(case,c):
    g=ScenarioGovernance(case.repo);scope=json.loads(case.repo.artifact(c['scope_artifact']).read_text())
    decisions={r['Product_ID']+'|'+r['Region']:{'disposition':'INCLUDE' if r['Product_ID']=='P1' and r['Region']=='NCR' else 'EXCLUDE','reason':'SYNTHETIC_TEST_SCOPE_ONLY'} for r in scope['scope_records']}
    return g.scope_request(c['candidate_id'],decisions)

def signed(case,req,role):
    g=ScenarioGovernance(case.repo)
    evidence=case.repo.blob(b'SYNTHETIC_TEST_ONLY_NOT_AN_ACTUAL_SIGNOFF')
    doc={'request_id':req['request_id'],'request_kind':'approval_request','role':role,'approver':'SYNTHETIC TEST ACTOR',
         'decision':'APPROVED','evidence_artifact_ids':[evidence],'conflict_resolution':'TEST_ONLY_CONFLICT_RESOLUTION', 'accepted_assumptions':req['assumptions']}
    p=case.root/'sources'/('signoff_'+role+'.json');p.write_text(json.dumps(doc))
    return g.record_signoff(p,attest_recorded=True)

def promoted(case,package=None):
    policy,c=candidate(case,package);req=scope_request(case,c);owner=signed(case,req,'DATA_OWNER');adviser=signed(case,req,'ADVISER')
    with patch('services.scenario_governance.preflight',return_value={'execution_ready':True,'fixture':'MOCKED_LEGACY_PREFLIGHT_NOT_OPERATIONAL'}):
        out=ScenarioGovernance(case.repo).promote(req['request_id'],owner['record_id'],adviser['record_id'])
    return out,c,req

def permit(case,out,seed=42):
    env=code_environment()
    d={'workload_id':out['workload_id'],'approval_id':out['approval_id'],'code_sha256':env['code_sha256'],'environment_sha256':env['environment_sha256'],
       'seed':seed,'networks':['CENTRALIZED','DECENTRALIZED'],'authorized_by':'SYNTHETIC TEST OPERATOR','expires_at':time.time()+600,
       'evidence_artifact_ids':[case.repo.blob(b'SYNTHETIC_RUN_AUTHORIZATION_ONLY')]}
    path=case.root/'sources/permit.json';path.write_text(json.dumps(d))
    return record_permit(case.repo,path,attest_authorized=True)
