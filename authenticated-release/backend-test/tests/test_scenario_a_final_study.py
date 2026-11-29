"""Actual miniature engine tests; approval/identity mocks are NOT company permits."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from governed.adapter import frame_hash
from governed.fixtures import build
from governed.final_study import execute_approved_pair, prepare, export_preparation, conditional_inputs, _validate_source, _stock_checks, A_HASH, A_PACKAGE, A_TOTAL
from governed.service import PACKAGE
from services.staging_settings import StagingError


class FinalStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.adapter = build(Path(cls.temp.name) / 'miniature', PACKAGE)
        cls.pair = [cls.adapter.load(n, 'COSTED476') for n in ['CENTRALIZED', 'DECENTRALIZED']]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.repo = Mock()
        self.repo.get.return_value = {'seed': 101}
        self.request = {'plan_id': 'TEST_ONLY', 'permit_id': 'TEST_ONLY'}

    def run_miniature(self, pair=None, boundary=True):
        pair = deepcopy(self.pair if pair is None else pair)
        for t in pair:
            t.frames['supplier_routes']['Status'] = 'APPROVED'  # Disposable fixture only.
        # Both mocks are explicit: these are never evidence of company readiness.
        with patch('governed.final_study.runtime_projection', return_value=({'complete_tlc_claim': boundary}, pair)), \
                patch('governed.final_study._validate_source'), \
                patch('governed.final_study.validate_binding') as gate:
            result = execute_approved_pair(self.repo, self.request)
            self.assertEqual(gate.call_count, 3)
            return result

    def test_default_execution_disabled_before_any_engine(self):
        self.repo.settings = SimpleNamespace(execution_enabled=False)
        with patch('governed.final_study.PairedExperimentEngine') as engine:
            with self.assertRaises(StagingError) as error:
                execute_approved_pair(self.repo, self.request)
            self.assertEqual(error.exception.code, 'EXECUTION_DISABLED')
            engine.assert_not_called()

    def test_missing_permit_never_constructs_engine(self):
        with patch('governed.final_study.runtime_projection', side_effect=StagingError('PERMIT_REQUIRED', 'TEST', 403)), \
                patch('governed.final_study.PairedExperimentEngine') as engine:
            with self.assertRaises(StagingError):
                execute_approved_pair(self.repo, self.request)
            engine.assert_not_called()

    def test_fixture_cannot_prepare_company_study(self):
        with self.assertRaisesRegex(ValueError, 'NOT_FIXTURE'):
            prepare(self.adapter, 'COSTED476')

    def test_fixture_and_scenario_b_rejected_by_identity(self):
        t = deepcopy(self.pair[0])
        with self.assertRaisesRegex(ValueError, 'SCENARIO_A_IDENTITY'):
            _validate_source(t)
        t.lineage['forecast_sha256'] = 'dd4ee7b42bd3daff7eeb27ee092bd03e35eedf6f5703f5d96db8f1dbf87f066d'
        with self.assertRaisesRegex(ValueError, 'SCENARIO_A_IDENTITY'):
            _validate_source(t)

    def test_pair_mismatch_denied_before_engine(self):
        pair = deepcopy(self.pair)
        pair[1].demand.loc[0, 'Regional_Forecast_Qty'] += 1
        with patch('governed.final_study.PairedExperimentEngine') as engine:
            with self.assertRaisesRegex(ValueError, 'PAIR_MISMATCH'):
                self.run_miniature(pair)
            engine.assert_not_called()

    def test_wrong_network_pair_denied(self):
        with self.assertRaisesRegex(ValueError, 'NETWORK_PAIR'):
            self.run_miniature(list(reversed(self.pair)))

    def test_cost_boundary_mismatch_denied(self):
        pair = deepcopy(self.pair)
        pair[1].cost_boundary = {'different': True}
        with patch('governed.final_study.PairedExperimentEngine') as engine:
            with self.assertRaisesRegex(ValueError, 'PAIR_MISMATCH'):
                self.run_miniature(pair)
            engine.assert_not_called()

    def test_real_miniature_both_networks_all_seven_kpis(self):
        result = self.run_miniature()
        self.assertEqual(len(result['networks']), 2)
        self.assertFalse(result['official'])
        self.assertFalse(result['dss_publication'])
        self.assertIsNone(result['final_recommendation'])
        for network in result['networks']:
            self.assertEqual(len(network['kpis']), 7)
            self.assertTrue(all(x['value'] is not None for x in network['kpis']))
            self.assertAlmostEqual(network['total_logistics_cost'], sum(x['value'] for x in network['cost_components']))
        self.assertEqual(result['accounting']['source_quantity'], 63.)
        self.assertAlmostEqual(result['accounting']['source_quantity'], result['accounting']['proposed_quantity'] + result['accounting']['complement_quantity'])

    def test_boundary_not_approved_tlc_null(self):
        result = self.run_miniature(boundary=False)
        for network in result['networks']:
            self.assertIsNone(network['total_logistics_cost'])
            self.assertGreater(network['partial_cost_subtotal'], 0)

    def test_seed_reproducible_and_source_not_mutated(self):
        before = [frame_hash(t.frames['supplier_routes']) for t in self.pair]
        self.assertEqual(self.run_miniature(), self.run_miniature())
        self.assertEqual(before, [frame_hash(t.frames['supplier_routes']) for t in self.pair])

    def test_expired_recheck_prevents_engine(self):
        with patch('governed.final_study.runtime_projection', return_value=({'complete_tlc_claim': True}, self.pair)), \
                patch('governed.final_study._validate_source'), \
                patch('governed.final_study.validate_binding', side_effect=StagingError('EXPIRED', 'TEST', 403)), \
                patch('governed.final_study.PairedExperimentEngine') as engine:
            with self.assertRaises(StagingError):
                execute_approved_pair(self.repo, self.request)
            engine.assert_not_called()

    def test_corrupt_inventory_rejected(self):
        from governed.engine_bridge import PairedExperimentEngine
        t = deepcopy(self.pair[0])
        t.frames['supplier_routes']['Status'] = 'APPROVED'
        engine = PairedExperimentEngine(scenario=t.config['network'], whatif_values=t.values,
                                       demand=t.demand, random_seed=101, **t.frames)
        events, stock = engine.run()
        stock.loc[0, 'Final_On_Hand'] += 1
        with self.assertRaisesRegex(ValueError, 'STOCK_BALANCE'):
            _stock_checks(t, engine, events, stock)

    def test_equal_total_but_wrong_region_delivery_rejected(self):
        from governed.engine_bridge import PairedExperimentEngine
        t = deepcopy(self.pair[0])
        t.frames['supplier_routes']['Status'] = 'APPROVED'
        engine = PairedExperimentEngine(scenario=t.config['network'], whatif_values=t.values,
                                       demand=t.demand, random_seed=101, **t.frames)
        events, stock = engine.run()
        index = events.index[events.Event_Type.eq('DELIVERY_COMPLETED')][0]
        events.loc[index, 'Region'] = 'WRONG_REGION'
        with self.assertRaisesRegex(ValueError, 'DEMAND_COHORT'):
            _stock_checks(t, engine, events, stock)

    def test_source_requires_exact_original_identity_and_full_coverage(self):
        t = deepcopy(self.pair[0])
        # Metadata-only unit fixture: it is never passed to a numerical engine.
        t.lineage.update(forecast_sha256=A_HASH, company_workload=True)
        t.config['forecast']['package_id'] = A_PACKAGE
        t.accounting.update(source_products=758, source_records=39416, source_quantity=A_TOTAL)
        _validate_source(t)
        for field, value in [('source_products', 736), ('source_records', 38272), ('source_quantity', A_TOTAL + 1)]:
            bad = deepcopy(t)
            bad.accounting[field] = value
            with self.assertRaisesRegex(ValueError, 'SCENARIO_A_IDENTITY'):
                _validate_source(bad)

    def test_preparation_export_content_addressed_and_idempotent(self):
        adapter = SimpleNamespace(root=Path(self.temp.name).resolve() / 'inputs')
        with tempfile.TemporaryDirectory() as root, patch('governed.final_study.prepare', return_value={'proposed_only': True}):
            root = Path(root).resolve()
            path = export_preparation(adapter, 'COSTED476', root / 'external')
            self.assertEqual(path, export_preparation(adapter, 'COSTED476', root / 'external'))
            path.write_text('CHANGED')
            with self.assertRaisesRegex(ValueError, 'CONFLICT'):
                export_preparation(adapter, 'COSTED476', root / 'external')

    def test_export_into_repository_or_sources_forbidden(self):
        repo = Path(__file__).resolve().parents[2]
        adapter = SimpleNamespace(root=Path(self.temp.name).resolve() / 'inputs')
        with patch('governed.final_study.prepare') as prepare_mock:
            for path in [repo / 'not-created', adapter.root / 'not-created']:
                with self.assertRaisesRegex(ValueError, 'EXTERNAL_DESTINATION'):
                    export_preparation(adapter, 'COSTED476', path)
            prepare_mock.assert_not_called()

    def test_conditional_tables_have_real_values_but_no_fabricated_acceptance_or_events(self):
        study=dict(accounting=self.pair[0].accounting,sources={})
        with patch('governed.final_study.prepare',return_value=study):
            tables,review=conditional_inputs(self.adapter)
        self.assertEqual(len(tables),9)
        for name in ['prospective_shipments','prospective_shipment_lines','prospective_cost_acceptance']:
            self.assertTrue(tables[name].empty)
            self.assertIn('Scenario',tables[name].columns)
        self.assertTrue(tables['prospective_product_physics'].Unit_CBM.isna().all())
        self.assertEqual(len(tables['prospective_product_values']),2)
        self.assertEqual(set(tables['prospective_product_values'].Scenario),{'CENTRALIZED','PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'})
        self.assertTrue(tables['prospective_expenses'].Quantity.eq(12.).all())
        self.assertTrue(tables['prospective_expenses'].Period_End_Day.eq(364.).all())
        self.assertEqual(review['reporting']['observation_max_days'],392)
        self.assertIsNone(review['accepted_by'])
        for frame in tables.values():
            if not frame.empty and 'Acceptance_Status' in frame:
                self.assertTrue(frame.Acceptance_Status.eq('NOT_APPROVED').all())
        rule=review['normalization_rule']
        self.assertEqual(sum(item['weight'] for item in rule['items']),100)
        self.assertEqual(rule['status'],'NOT_APPROVED')
        expected=sum(q*self.pair[0].products[sku]['Unit_Cost_PHP'] for sku,q in self.pair[0].demand.groupby('Product_ID').Regional_Forecast_Qty.sum().items())
        self.assertAlmostEqual(review['tlc_reference_php'],expected)

    def test_reporting_horizon_preserves_late_delivery_drain_and_stock(self):
        from governed.engine_bridge import PairedExperimentEngine
        from pandas.testing import assert_frame_equal
        t=deepcopy(self.pair[0])
        weeks=sorted(t.demand.Forecast_Week.unique())
        t.demand['Forecast_Week']=t.demand.Forecast_Week.replace({weeks[-1]:'2026-12-27'})
        t.frames['supplier_routes']['Status']='APPROVED'
        t.values.update(evaluation_horizon_days=392,customer_mode_manila='SEA',customer_mode_regional='SEA')
        old=PairedExperimentEngine(scenario=t.config['network'],whatif_values=deepcopy(t.values),demand=t.demand,random_seed=101,**t.frames)
        old_events,old_stock=old.run()
        t.values['reporting_horizon_days']=364
        new=PairedExperimentEngine(scenario=t.config['network'],whatif_values=t.values,demand=t.demand,random_seed=101,**t.frames)
        events,stock=new.run()
        self.assertGreater(float(new.env.now),364)
        self.assertLessEqual(float(new.env.now),392)
        self.assertTrue(stock.Availability_Tracked_Days.eq(364).all())
        self.assertTrue(old_stock.Availability_Tracked_Days.eq(392).all())
        assert_frame_equal(events,old_events)
        _stock_checks(t,new,events,stock)
        self.assertLess(stock.Inventory_Quantity_Day_Area.sum(),old_stock.Inventory_Quantity_Day_Area.sum())

    def test_reporting_horizon_cannot_drop_demand_or_exceed_observation(self):
        from governed.engine_bridge import PairedExperimentEngine
        t=deepcopy(self.pair[0]);t.frames['supplier_routes']['Status']='APPROVED'
        for days in [True,0,float('nan'),393,1]:
            with self.subTest(days=days):
                values=dict(t.values,reporting_horizon_days=days)
                with self.assertRaises(ValueError):
                    PairedExperimentEngine(scenario=t.config['network'],whatif_values=values,demand=t.demand,random_seed=101,**t.frames)

    def test_advisory_binding_rejects_changed_quantity_dates_ids_and_base_units(self):
        from services.capstone_results import scenario_a_advisory_binding
        with patch('governed.adapter.Adapter') as adapter:
            adapter.return_value.load.return_value=self.pair[0]
            import pandas as pd
            tables={'demand':self.pair[0].demand.copy(),'product_master':pd.DataFrame([dict(Product_ID=k,UOM=v['Base_UOM']) for k,v in self.pair[0].products.items()])}
            # Source loader mocked with miniature data; never a company result.
            self.assertEqual(scenario_a_advisory_binding(tables,A_PACKAGE)['forecast_sha256'],A_HASH)
            for field,value in [('Regional_Forecast_Qty',999),('Forecast_Week','2025-01-05'),('Product_ID','OLD_736'),('Base_UOM','WRONG_UNIT')]:
                bad=dict(tables,demand=tables['demand'].copy());bad['demand'].loc[0,field]=value
                with self.assertRaisesRegex(ValueError,'DEMAND_OR_BASE_UOM_MISMATCH'):
                    scenario_a_advisory_binding(bad,A_PACKAGE)
            bad=dict(tables,product_master=tables['product_master'].copy());bad['product_master'].loc[0,'UOM']='WRONG_UNIT'
            with self.assertRaisesRegex(ValueError,'CANONICAL_PRODUCT_UOM_MISMATCH'):
                scenario_a_advisory_binding(bad,A_PACKAGE)


if __name__ == '__main__':
    unittest.main()


class CapstoneRuntimePreparationTests(unittest.TestCase):
    setUpClass = classmethod(FinalStudyTests.setUpClass.__func__)
    tearDownClass = classmethod(FinalStudyTests.tearDownClass.__func__)
    """Preparation-only synthetic projections; not evidence of real execution."""
    def test_runtime_preparation_preserves_proposals_and_complete_supply(self):
        import pandas as pd
        from governed.final_study import capstone_runtime_inputs
        from services.capstone_inputs import validated_central_supply_plan
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);refs=root/'inputs/references';refs.mkdir(parents=True)
            policy=pd.read_csv(self.adapter.root/'inputs/references/policy.csv')
            policy['Satellite_Eligible_Flag']=policy.Hub_ID.ne('MANILA')
            policy['Policy_Status']='READY_SYNTHETIC'
            policy['Policy_Source']='SYNTHETIC_PROJECTION_ONLY'
            policy.to_csv(refs/'policy.csv',index=False)
            (refs/'lead_times.csv').write_bytes((PACKAGE/'inputs/references/lead_times.csv').read_bytes())
            adapter=Mock(root=root);adapter.load.side_effect=lambda network,scope:deepcopy(self.pair[0 if network=='CENTRALIZED' else 1])
            with patch('governed.final_study.conditional_inputs',return_value=({},{})):
                tables,review=capstone_runtime_inputs(adapter)
            self.assertFalse(tables['config'].iloc[0].Active_Flag)
            self.assertTrue(tables['lanes'].Method_Acceptance_Status.eq('NOT_APPROVED').all())
            self.assertTrue(tables['lanes'].Supplier_Processing_Days.isna().all())
            self.assertTrue(tables['supplier_origins'].Supplier_ID.str.startswith('MODEL_').all())
            self.assertTrue(tables['opening_coverage'].Opening_Coverage_Qty.eq(0).all())
            self.assertAlmostEqual(tables['supplier_orders'].Quantity.sum(),self.pair[0].demand.Regional_Forecast_Qty.sum())
            central=validated_central_supply_plan(tables)
            self.assertTrue(central.Demand_Day.eq(central.Order_Day+60).all())
            self.assertAlmostEqual(central.Planned_Import_Qty.sum(),tables['supplier_orders'].Quantity.sum())
            self.assertEqual(len(tables['opening_inventory']),len(self.pair[1].frames['inventory_policy']))
            self.assertEqual(review['runtime_preparation']['method_acceptance'],'NOT_APPROVED')
            self.assertFalse(review['runtime_preparation']['execution_enabled'])
