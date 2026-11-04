"""Allowlisted staging tests only. Reject training imports and real engine runs."""
import importlib.abc,sys,unittest,json,time
from pathlib import Path
from unittest.mock import patch
MODULES=['test_staging_isolation','test_scenario_packages','test_saved_forecast_metadata','test_scenario_coverage','test_allocation_conservation','test_scenario_preflight',
 'test_saved_simulation_jobs','test_staging_scenario_api','test_staging_artifact_api','test_staging_simulation_api','test_staging_kpi_contract',
 'test_staging_dss','test_scenario_comparison_api','test_staging_contracts','test_verified_scenario_acceptance','test_no_official_writes']
FINAL_MODULES=['test_fixed_reference_policy','test_historical_share_scope','test_provisional_evidence','test_missing_cost_evidence',
 'test_resource_unavailable','test_approval_binding','test_pending_rule_approval','test_final_execution_gate','test_final_governance_api','test_supported_kpi_calculations']
MODULES += FINAL_MODULES
MODULES += ['test_compliance','test_gap_closure','test_gap_scheduler']
class NoTraining(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.startswith(('analytics.forecasting','services.recalculation_service','services.pipeline_worker')) or fullname in {'api.main','database.database'}:
            raise AssertionError('Forbidden phase1 import: '+fullname)
        return None

def main():
    guard=NoTraining();sys.meta_path.insert(0,guard)
    suite=unittest.TestSuite();loader=unittest.TestLoader()
    for name in MODULES:suite.addTests(loader.loadTestsFromName('tests.'+name))
    suite.addTests(loader.loadTestsFromName('analytics.simulation.tests.test_runner_context'))
    start=time.time()
    with patch('analytics.simulation.engine.MedTekSimulation.run',side_effect=AssertionError('Numerical simulation forbidden in safe suite')):
        result=unittest.TextTestRunner(verbosity=2).run(suite)
    summary={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'successful':result.wasSuccessful(),
             'elapsed_seconds':time.time()-start,'company_numerical_simulations':0,'numerical_execution_scope':'MOCKS_AND_DISPOSABLE_DIRECT_ENGINE_FIXTURES_ONLY','forecast_training':0,'safe_module_allowlist':MODULES+['analytics.simulation.tests.test_runner_context'],
             'failure_details':[str(t)+'\n'+msg for t,msg in result.failures+result.errors]}
    (Path(__file__).resolve().parents[1]/'evidence/TEST_RESULTS.json').write_text(json.dumps(summary,indent=2))
    raise SystemExit(not result.wasSuccessful())
if __name__=='__main__':main()
