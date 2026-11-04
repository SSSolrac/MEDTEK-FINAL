from unittest.mock import patch
import pandas as pd
from tests.staging_support import BaseCase
from services.scenario_preflight import preflight
class PreflightTests(BaseCase):
    def test_missing_flow_input_not_cost_zero(self):
        p=preflight(pd.DataFrame(),{});self.assertFalse(p['execution_ready']);self.assertEqual(p['cost_readiness'],'NOT_READY');self.assertIn('RESOURCE_CAPACITY_UNAVAILABLE',p['metric_limitations'])
    def test_cost_gaps_do_not_override_approved_ready_flow(self):
        refs={r:pd.DataFrame() for r in ['policy','hub_map','master','lead_times','satellite_policy']}
        with patch('services.scenario_preflight.validate_simulation_inputs',return_value=pd.DataFrame()),patch('services.scenario_preflight.production_ready',return_value=True):
            self.assertTrue(preflight(pd.DataFrame(),refs,approval_status='APPROVED')['execution_ready'])
            self.assertFalse(preflight(pd.DataFrame(),refs)['execution_ready'])
    def test_required_manila_state_differs_from_satellite_fallback(self):
        from services.scenario_coverage import assess_products
        from services.saved_forecast_service import SavedForecastService
        refs=dict(self.refs);refs['policy']=refs['policy'].iloc[0:0]
        p=assess_products(SavedForecastService(self.repo).data(self.a),refs)[0]
        self.assertIn('CENTRALIZED_MANILA_POLICY_MISSING_OR_NOT_READY',p['flow_blockers'])
        self.assertTrue(any(not x['ready'] for x in p['hub_states']))
