"""Source-only security/configuration tests; no confidential fixtures needed."""
import unittest,os,tempfile,sys
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'))
from release_config import configuration
from services.staging_settings import StagingSettings,StagingError
from services.scenario_repository import ScenarioRepository
from database.migrate_staging_schema import initialize
from api.staging_main import create_app
from fastapi.testclient import TestClient
class IntegrationSafety(unittest.TestCase):
 def test_env_cannot_enable_company_execution(self):
  with tempfile.TemporaryDirectory() as w,patch.dict(os.environ,{'MEDTEK_STAGING_ROOT':str(Path(w)/'state'),'MEDTEK_STAGING_EXECUTION_ENABLED':'1'},clear=True):
   os.environ.update(configuration());os.environ['MEDTEK_STAGING_EXECUTION_ENABLED']='1';self.assertFalse(StagingSettings.from_env().execution_enabled)
 def test_no_private_evidence_returns_clear_status(self):
  with tempfile.TemporaryDirectory() as w,patch.dict(os.environ,configuration(Path(w)),clear=True):
   os.environ['MEDTEK_PRESENTATION_CONFIG']=str(Path(w)/'absent.json');settings=StagingSettings.from_env();initialize(settings);c=TestClient(create_app(settings));r=c.get('/api/staging/v1/ui/config');self.assertEqual(r.status_code,503);self.assertEqual(r.json()['detail']['code'],'PRIVATE_EVIDENCE_REQUIRED')
 def test_unapproved_jobs_denied_without_engine(self):
  with tempfile.TemporaryDirectory() as w,patch.dict(os.environ,configuration(Path(w)),clear=True):
   settings=StagingSettings.from_env();initialize(settings);c=TestClient(create_app(settings));r=c.post('/api/staging/v1/simulation-jobs',json=dict(workload_id='0'*64,approval_id='0'*64,seed=101,idempotency_key='source-only-deny'));self.assertEqual(r.status_code,503);self.assertEqual(r.json()['detail']['code'],'EXECUTION_DISABLED')
 def test_remote_main_app_remains_default(self):
  s=(R/'src/App.tsx').read_text();self.assertIn("VITE_BACKEND_MODE==='governed'",s);self.assertIn('lazy(()=>import(',s);self.assertIn(': <LegacyApp />',s)
if __name__=='__main__':unittest.main(verbosity=2)
