"""New release checks: mock approvals are disposable, never company authorization."""
import os,sys,json,tempfile,unittest,copy,sqlite3,shutil
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'));sys.path.insert(0,str(R/'backend'));from release_config import configuration;os.environ.update(configuration())
from governed.handoff import make_plan,current_plan,validate_binding,runtime_projection,DECISIONS
from governed.adapter import identity,canonical,Adapter
from governed.fixtures import build
from governed.service import PACKAGE
from services.scenario_repository import ScenarioRepository
from services.staging_settings import StagingSettings,StagingError
from database.migrate_staging_schema import initialize
from api.staging_main import create_app
from fastapi.testclient import TestClient
import pandas as pd
class HandoffTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(dir=R/'backend/test-runs');self.root=Path(self.tmp.name);settings=replace(StagingSettings.from_env(),root=self.root/'state',database=self.root/'state/catalog.db');initialize(settings);self.repo=ScenarioRepository(settings);self.adapter=build(self.root/'fixtures',PACKAGE);self.plan=make_plan(self.repo,'COSTED476',42,adapter=self.adapter);self.bindings()
 def tearDown(self):self.tmp.cleanup()
 def bindings(self):
  plan=self.plan;wid=identity('TEST_WORKLOAD');aid=identity('TEST_APPROVAL');nid=identity('TEST_NETWORK');evidence=self.repo.blob(b'SYNTHETIC_TEST_EVIDENCE_NOT_COMPANY_APPROVAL');decisions={}
  for key,roles in DECISIONS.items():
   d=dict(schema='GOVERNED_DECISION_V1',plan_id=plan['plan_id'],decision_id=key,decision='APPROVED',approvers=[dict(role=x,name='TEST_'+x) for x in roles],accepted_profile_ids=plan['profile_ids'],approved_at='2026-01-01T00:00:00+08:00',evidence_artifact_ids=[evidence]);decisions[key]=self.repo.blob(canonical(d))
  self.capsule={k:plan[k] for k in ['profile_ids','configuration_ids','forecast_sha256','engine_demand_sha256','adapter_code_sha256','code_sha256','environment_sha256','seed','cost_boundary_sha256']};self.capsule.update(schema='GOVERNED_ADAPTER_BINDING_V1',plan_id=plan['plan_id'],workload_id=wid,approval_id=aid,network_spec_id=nid,decision_artifact_ids=decisions,claim_complete_tlc=True)
  self.request=dict(plan_id=plan['plan_id'],workload_id=wid,approval_id=aid,network_spec_id=nid,network_signoff_ids=[identity('TEST_OWNER'),identity('TEST_ADVISER')],claim_complete_tlc=True)
  ledger=pd.read_csv(self.adapter.root/'inputs/COSTED476_FULL_ACCOUNTING.csv');ledger.Simulation_Eligible_Flag=ledger.Proposed_Scope_Member;key=self.repo.blob(ledger.to_csv(index=False).encode());self.w=dict(schema_version=2,package_id=plan['forecast_package_id'],demand_artifact=key,ledger_artifact=key)
  pair=[self.adapter.load(n,'COSTED476') for n in ['CENTRALIZED','DECENTRALIZED']];self.refs={'policy':pd.concat([x.frames['inventory_policy'] for x in pair],ignore_index=True),'supplier_routes':pd.concat([x.frames['supplier_routes'] for x in pair],ignore_index=True)};self.refs['supplier_routes']['Status']='APPROVED';self.republish()
 def republish(self):
  capid=self.repo.blob(canonical(self.capsule));self.permit=dict(workload_id=self.request['workload_id'],approval_id=self.request['approval_id'],code_sha256=self.plan['code_sha256'],environment_sha256=self.plan['environment_sha256'],seed=42,networks=['CENTRALIZED','DECENTRALIZED'],authorized_by='TEST_RUN_AUTHORIZER',expires_at=4070908800.,evidence_artifact_ids=[capid],network_spec_id=self.request['network_spec_id'],network_signoff_ids=self.request['network_signoff_ids']);source=self.repo.blob(canonical(self.permit));self.request.update(binding_artifact_id=capid,permit_id=self.repo.put('execution_permit',dict(self.permit,source_artifact=source)))
 def validate(self):
  with patch('governed.handoff.validate_permit',return_value=self.w) as permit,patch('governed.handoff.validate_network_permit') as networkpermit,patch('governed.handoff.validate_network',return_value=({},self.refs)) as network,patch('governed.engine_bridge.PairedExperimentEngine',side_effect=AssertionError('No constructor in handoff')):
   out=validate_binding(self.repo,self.request,adapter=self.adapter);permit.assert_called_once();networkpermit.assert_called_once();network.assert_called_once();return out
 def test_plan_is_content_addressed_pending_and_nonexecuting(self):
  self.assertEqual(make_plan(self.repo,'COSTED476',42,adapter=self.adapter)['plan_id'],self.plan['plan_id']);self.assertEqual(self.plan['company_execution'],'DENIED');self.assertEqual(len(self.plan['required_decisions']),8);self.assertFalse(self.plan['execution_enabled']);self.assertEqual(self.repo.list('workload'),[]);self.assertEqual(self.repo.list('approval'),[])
 def test_all_mocked_bindings_validate_but_never_authorize(self):
  b=self.validate();self.assertEqual(b['status'],'BINDING_VALIDATED_NOT_EXECUTION_AUTHORIZED');self.assertFalse(b['execution_allowed']);self.assertFalse(b['numerical_engine_constructed']);self.assertEqual(b['jobs_created'],0)
 def test_current_plan_get_does_not_write_documents(self):
  before=self.repo.list('governed_handoff_plan');current_plan(self.repo,self.plan['plan_id'],adapter=self.adapter);self.assertEqual(before,self.repo.list('governed_handoff_plan'))
 def test_missing_or_expired_permit_is_not_bypassed(self):
  with patch('governed.handoff.validate_permit',side_effect=StagingError('PERMIT_EXPIRED','TEST',409)) as p,patch('governed.handoff.validate_network') as network:
   with self.assertRaises(StagingError) as cm:validate_binding(self.repo,self.request,adapter=self.adapter)
   self.assertEqual(cm.exception.code,'PERMIT_EXPIRED');network.assert_not_called()
 def test_network_signoff_guard_not_bypassed(self):
  with patch('governed.handoff.validate_permit',return_value=self.w),patch('governed.handoff.validate_network_permit',side_effect=StagingError('NETWORK_PERMIT_BINDING','TEST',409)):
   with self.assertRaisesRegex(StagingError,'TEST'):validate_binding(self.repo,self.request,adapter=self.adapter)
 def test_missing_independent_decision_blocks(self):
  self.capsule['decision_artifact_ids'].pop('D2_OPENING_INVENTORY');self.republish()
  with self.assertRaisesRegex(StagingError,'Eight separate'):self.validate()
 def test_pending_decision_blocks(self):
  key='D6_REPORT_ONLY_CAPACITY';doc=json.loads(self.repo.artifact(self.capsule['decision_artifact_ids'][key]).read_text());doc['decision']='PENDING';self.capsule['decision_artifact_ids'][key]=self.repo.blob(canonical(doc));self.republish()
  with self.assertRaisesRegex(StagingError,'pending'):self.validate()
 def test_profile_mismatch_blocks(self):
  self.capsule['profile_ids']['CENTRALIZED']='0'*64;self.republish()
  with self.assertRaisesRegex(StagingError,'Exact forecast'):self.validate()
 def test_cost_boundary_mismatch_blocks(self):
  self.capsule['cost_boundary_sha256']='0'*64;self.republish()
  with self.assertRaisesRegex(StagingError,'Exact forecast'):self.validate()
 def test_wrong_approver_roles_block(self):
  key='D1_PRODUCT_SCOPE';doc=json.loads(self.repo.artifact(self.capsule['decision_artifact_ids'][key]).read_text());doc['approvers']=doc['approvers'][:1];self.capsule['decision_artifact_ids'][key]=self.repo.blob(canonical(doc));self.republish()
  with self.assertRaisesRegex(StagingError,'Named required'):self.validate()
 def test_plan_change_requires_new_review(self):
  bad={k:v for k,v in self.plan.items() if k!='plan_id'};bad['adapter_code_sha256']='0'*64;key=self.repo.put('governed_handoff_plan',bad)
  with self.assertRaisesRegex(StagingError,'new review'):current_plan(self.repo,key,adapter=self.adapter)
 def test_scope_or_ledger_loss_blocks(self):
  f=pd.read_csv(self.repo.artifact(self.w['ledger_artifact']));f=f.iloc[1:];key=self.repo.blob(f.to_csv(index=False).encode());self.w.update(demand_artifact=key,ledger_artifact=key)
  with self.assertRaisesRegex(StagingError,'Approved demand'):self.validate()
 def test_pending_routes_are_not_implicitly_approved(self):
  self.refs['supplier_routes']['Status']='PENDING_APPROVAL'
  with self.assertRaisesRegex(StagingError,'Approved policy/routes'):self.validate()
 def test_inventory_quantity_change_blocks(self):
  self.refs['policy'].loc[0,'Initial_Inventory']+=1
  with self.assertRaisesRegex(StagingError,'Approved policy/routes'):self.validate()
 def test_flow_cannot_claim_complete_tlc(self):
  self.plan=make_plan(self.repo,'FLOW549',42,adapter=self.adapter);self.request['plan_id']=self.plan['plan_id']
  with self.assertRaisesRegex(StagingError,'FLOW549'):validate_binding(self.repo,self.request,adapter=self.adapter)
 def test_runtime_projection_disabled_before_validation(self):
  with patch('governed.handoff.validate_binding',side_effect=AssertionError('Must not validate for disabled runtime')):
   with self.assertRaises(StagingError) as cm:runtime_projection(self.repo,self.request,adapter=self.adapter)
   self.assertEqual(cm.exception.code,'EXECUTION_DISABLED')
 def test_mock_enabled_projection_is_only_a_copy_not_an_execution(self):
  self.repo.settings=replace(self.repo.settings,execution_enabled=True)
  with patch('governed.handoff.validate_permit',return_value=self.w),patch('governed.handoff.validate_network_permit'),patch('governed.handoff.validate_network',return_value=({},self.refs)):
   b,pair=runtime_projection(self.repo,self.request,adapter=self.adapter)
  self.assertTrue(all(x.frames['supplier_routes'].Status.eq('APPROVED').all() for x in pair));self.assertTrue(self.adapter.load('CENTRALIZED','COSTED476').frames['supplier_routes'].Status.eq('PENDING_APPROVAL').all());self.assertFalse(b['execution_allowed'])
 def test_translation_cache_does_not_share_mutable_frames(self):
  a=self.adapter.load('CENTRALIZED','COSTED476');a.frames['supplier_routes']['Status']='APPROVED';b=self.adapter.load('CENTRALIZED','COSTED476');self.assertTrue(b.frames['supplier_routes'].Status.eq('PENDING_APPROVAL').all())
 def test_translation_cache_rechecks_source_hashes(self):
  self.adapter.load('CENTRALIZED','COSTED476');p=self.adapter.root/'inputs/COSTED476_DEMAND.csv';p.write_bytes(p.read_bytes()+b'\n')
  with self.assertRaisesRegex(ValueError,'REFERENCE_INTEGRITY'):self.adapter.load('CENTRALIZED','COSTED476')
 def test_previous_workspaces_rejected_as_staging_destinations(self):
  from services.staging_settings import clean_path
  for name in ['MedTek-Governed-Experiment-Adapter','MedTek-WhatIf-Simulation','MedTek-Simulation-Experiment-Preparation']:
   with self.assertRaises(StagingError):clean_path(Path.home()/'Downloads'/name/'forbidden-output')
 def test_configuration_relocation_retains_default_deny(self):
  dest=self.root/'relocated-release';cfg=configuration(dest);self.assertEqual(cfg['MEDTEK_STAGING_ROOT'],str(dest/'.local/governed/state'));self.assertEqual(cfg['MEDTEK_STAGING_EXECUTION_ENABLED'],'0');self.assertIn(str(dest/'.private'),cfg['MEDTEK_STAGING_INPUT_ROOTS'])

 def test_invalid_unapproved_api_contract(self):
  c=TestClient(create_app(self.repo.settings));r=c.post('/api/staging/v1/governed/handoff/plans',json={'scope':'FLOW549','seed':True,'variant':'REFERENCE'});self.assertEqual(r.status_code,422);r=c.post('/api/staging/v1/governed/handoff/validate',json={'approved':True});self.assertEqual(r.status_code,422)
 def test_retained_main_engine_and_accepted_assemblers(self):
  import hashlib
  refs={'backend/analytics/simulation/engine.py': '3f269255e27861108089eae876a8784cb9fdc4054fdaef340991cb5ee4e59eaf', 'backend/analytics/simulation/kpi.py': 'bfff49abfb3ad6d99ad3b7b41371d657434ea3cb9647f6272a8ed41d969e2114', 'backend/whatif/engine.py': '4107d67038a7c91c2c55e72a422df475ead321f28c83e0898e9919208d2ab7f5', 'backend/governed/metrics.py': '63ca4e2982bdf5d191024ded587c7120cbe56576feb33a37d9270d3b75147fb9'}
  for rel,digest in refs.items():self.assertEqual(hashlib.sha256((R/rel).read_bytes()).hexdigest(),digest)

if __name__=='__main__':unittest.main(verbosity=2)
