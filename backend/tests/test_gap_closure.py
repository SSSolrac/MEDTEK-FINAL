"""Deterministic disposable fixtures. No real MedTek numerical simulation."""
from pathlib import Path
import unittest,json,copy
from unittest.mock import patch,Mock
from types import SimpleNamespace
import pandas as pd
from tests.staging_support import BaseCase
from compliance.direct_engine import DirectHubSimulation
from analytics.simulation.engine import SimulationInputError
from services.staging_settings import StagingError

SOURCE='a'*64

def direct_frames():
    demand=pd.DataFrame([dict(Product_ID='P1',Region='MINDANAO',Forecast_Week=w,Regional_Forecast_Qty=10.,Simulation_Eligible_Flag=True) for w in ['2026-01-04','2026-01-11']])
    policies=[];routes=[]
    for network,hubs in [('CENTRALIZED',['MANILA']),('DECENTRALIZED',['MANILA','CDO','DAVAO'])]:
        for hub in hubs:
            policies.append(dict(Scenario=network,Product_ID='P1',Hub_ID=hub,Base_UOM='PC',Initial_Inventory=10.,Initial_On_Order=0.,Initial_Backorder=0.,Policy_Ready_Flag=True,Required_Policy_Flag=True,Replenishment_Source='SUPPLIER_DIRECT',Replenishment_Lead_Time_Days=2.,Lead_Time_Source='SYNTHETIC_TEST_ONLY'))
            routes.append(dict(Scenario=network,Product_ID='P1',Hub_ID=hub,Origin='SUPPLIER',Lead_Time_Days=2.,Transport_Mode='TEST_MODE',Source_SHA256=SOURCE,Status='APPROVED'))
    mapping=pd.DataFrame([dict(Scenario='DECENTRALIZED',Region='MINDANAO',Primary_Hub=h,Allocation_Share=s,Active_Flag=True,Mapping_Status='APPROVED') for h,s in [('CDO',.4),('DAVAO',.6)]])
    leads=pd.DataFrame([dict(Movement_Class=movement,Transport_Mode=mode,Min_Lead_Time_Days=1.,Max_Lead_Time_Days=1.,Expected_Lead_Time_Days=1.,Direct_Model_Use_Flag=True,Distribution='FIXED',Source='SYNTHETIC_TEST_ONLY') for movement,mode in [('MANILA_TO_CUSTOMER','SEA'),('SATELLITE_TO_CUSTOMER','LAND'),('MANILA_TO_CUSTOMER','LAND')]])
    return dict(demand=demand,inventory_policy=pd.DataFrame(policies),supplier_routes=pd.DataFrame(routes),hub_region_map=mapping,client_lead_time_rules=leads)

def direct(network='DECENTRALIZED',**changes):
    args=direct_frames();args.update(changes)
    return DirectHubSimulation(scenario=network,**args)

class DirectEngineTests(unittest.TestCase):
    def test_both_networks_plan_same_demand_without_upstream_duplicate(self):
        central=direct('CENTRALIZED');regional=direct()
        self.assertEqual(set(central.direct_plan.Hub_ID),{'MANILA'})
        self.assertEqual(set(regional.direct_plan.Hub_ID),{'CDO','DAVAO'})
        self.assertAlmostEqual(central.direct_plan.Quantity.sum(),10.)
        self.assertAlmostEqual(regional.direct_plan.Quantity.sum(),10.)
        self.assertAlmostEqual(sum(regional.opening_coverage.values()),10.)
        self.assertEqual(len(regional.direct_plan.Shipment_ID.unique()),len(regional.direct_plan))
    def test_fallback_imports_directly_to_manila_and_collapses_split(self):
        f=direct_frames();f['inventory_policy']=f['inventory_policy'][f['inventory_policy'].Hub_ID.eq('MANILA')]
        engine=direct(**f)
        self.assertEqual(set(engine.direct_plan.Hub_ID),{'MANILA'});self.assertEqual(engine.direct_plan.Quantity.sum(),10.)
        self.assertEqual(len(engine.resolve_region_allocations('MINDANAO','P1')),1)
    def test_actual_order_and_receipt_mutate_correct_hub_once(self):
        e=direct();row=e.direct_plan.iloc[0].to_dict();s=e.inventory[('P1',row['Hub_ID'])];opening=s.on_hand
        e.env=SimpleNamespace(now=row['Order_Day'])
        e.apply_supplier_order(row);e.apply_supplier_order(row)
        self.assertAlmostEqual(s.on_order,row['Quantity']);self.assertEqual(s.on_hand,opening)
        e.env.now=row['Demand_Day'];e.apply_supplier_receipt(row);e.apply_supplier_receipt(row)
        self.assertEqual(s.on_order,0.);self.assertAlmostEqual(s.on_hand,opening+row['Quantity'])
        self.assertEqual(e.inventory[('P1','MANILA')].on_hand,10.)
        events=e.logger.to_frame();self.assertEqual(events.Event_Type.tolist(),['REPLENISHMENT_ORDER','REPLENISHMENT_RECEIPT'])
        self.assertTrue(events.Movement_Class.eq('SUPPLIER_TO_HUB').all())
    def test_receipt_requires_order_time_and_unchanged_plan(self):
        e=direct();r=e.direct_plan.iloc[0].to_dict();e.env=SimpleNamespace(now=7.)
        with self.assertRaises(SimulationInputError):e.apply_supplier_receipt(r)
        with self.assertRaises(SimulationInputError):e.apply_supplier_order(dict(r,Quantity=999.))
        e.env.now=0.
        with self.assertRaises(SimulationInputError):e.apply_supplier_order(r)
    def test_missing_duration_duplicate_and_invalid_route_block_before_events(self):
        f=direct_frames();f['supplier_routes'].loc[1,'Lead_Time_Days']=None
        with self.assertRaises(SimulationInputError):direct(**f)
        f=direct_frames();f['supplier_routes']=pd.concat([f['supplier_routes'],f['supplier_routes'].iloc[[2]]])
        with self.assertRaises(SimulationInputError):direct(**f)
        f=direct_frames();f['supplier_routes'].loc[2,'Origin']='MANILA'
        with self.assertRaises(SimulationInputError):direct(**f)
    def test_explicit_opening_stock_and_initial_commitments_are_required(self):
        f=direct_frames();f['inventory_policy']['Initial_Inventory']=0.
        with self.assertRaises(SimulationInputError):direct(**f)
        f=direct_frames();f['inventory_policy']['Initial_On_Order']=5.
        with self.assertRaises(SimulationInputError):direct(**f)
    def test_no_legacy_monthly_transfers_or_duplicate_dynamic_imports(self):
        e=direct();self.assertIsNone(e.schedule_inventory_reviews())
        with self.assertRaises(SimulationInputError):e._request_satellite_transfer()
        with self.assertRaises(SimulationInputError):e._place_supplier_replenishment()
        e.env=Mock();e.schedule_supplier_import_plan()
        self.assertEqual(e.env.process.call_count,4)
        # Close unused generators explicitly in this scheduling-contract fixture.
        for call in e.env.process.call_args_list:call.args[0].close()
        with self.assertRaises(SimulationInputError):e.schedule_supplier_import_plan()
    def test_non_geographic_input_is_rejected_instead_of_redistributed(self):
        f=direct_frames();f['demand']['Region']='INTERCO'
        with self.assertRaises(SimulationInputError):direct('CENTRALIZED',**f)

class NetworkContractTests(BaseCase):
    def test_network_spec_and_two_external_signoffs_are_bound(self):
        from compliance.network_contract import record_spec,record_signoff,validate
        wid,_=self.workload();f=direct_frames()
        refs={k:self.repo.blob(f[v].to_csv(index=False).encode()) for k,v in [('policy','inventory_policy'),('supplier_routes','supplier_routes')]}
        spec=dict(workload_id=wid,package_id=self.a,model_version='ADVISER_DIRECT_HUB_V1',customer_model='EXISTING_GEOGRAPHY_PROXY_V1',profile_refs=refs)
        src=self.root/'sources';(src/'network.json').write_text(json.dumps(spec));sid=record_spec(self.repo,src/'network.json');signoffs=[]
        for role in ['DATA_OWNER','ADVISER']:
            path=src/(role+'.json');path.write_text(json.dumps(dict(network_spec_id=sid,role=role,approved_by='TEST_ONLY',status='APPROVED',accepted_model_version='ADVISER_DIRECT_HUB_V1')))
            with self.assertRaises(StagingError):record_signoff(self.repo,path)
            signoffs.append(record_signoff(self.repo,path,attest_recorded=True))
        s,_=validate(self.repo,sid,wid,signoffs);self.assertEqual(s['profile_refs'],refs)
        with self.assertRaises(StagingError):validate(self.repo,sid,wid,[signoffs[0],signoffs[0]])
    def test_old_permit_cannot_authorize_new_network(self):
        from services.scenario_execution_contract import validate_network_permit
        key=self.repo.put('execution_permit',{'test':'not_a_network_authorization'})
        with self.assertRaises(StagingError):validate_network_permit(self.repo,key,'a'*64,[])
    def test_real_child_requires_explicit_direct_network_even_with_old_permit(self):
        from services.staging_worker import child_execute
        from services.saved_simulation_service import SavedSimulationService
        wid,aid=self.workload();svc=SavedSimulationService(self.repo);j=svc.enqueue(wid,aid,42,'old');job=svc.jobs.claim()
        with patch('services.staging_worker.validate_permit',create=True),patch('services.scenario_execution_contract.validate_permit',return_value={}):
            with self.assertRaises(StagingError):child_execute(self.repo,job)
    def test_api_capability_exposes_blocked_actual_inputs(self):
        with self.client() as c:
            r=c.get('/api/staging/v1/compliance/routing/direct-readiness/'+self.a)
            self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['software_status'],'IMPLEMENTED');self.assertEqual(r.json()['configured_spec_ids'],[])
class DirectConservationTests(unittest.TestCase):
    def test_customer_consumption_and_receipts_preserve_stock_and_quantity(self):
        e=direct();state=e.inventory[('P1','CDO')];opening=state.on_hand;row=e.direct_plan[e.direct_plan.Hub_ID.eq('CDO')].iloc[0].to_dict()
        with patch.object(e,'_schedule_customer_delivery'):
            e._process_customer_demand(product_id='P1',fulfillment_hub='CDO',region='MINDANAO',quantity=4.,primary_hub='CDO',allocation_share=.4,fallback_flag=False,order_id='TEST1')
            e.env=SimpleNamespace(now=row['Order_Day']);e.apply_supplier_order(row);e.env.now=row['Demand_Day'];e.apply_supplier_receipt(row)
            e._process_customer_demand(product_id='P1',fulfillment_hub='CDO',region='MINDANAO',quantity=4.,primary_hub='CDO',allocation_share=.4,fallback_flag=False,order_id='TEST2')
        self.assertAlmostEqual(state.on_hand,opening+4.-8.);self.assertEqual(state.on_order,0.)
        events=e.logger.to_frame();demand=events[events.Event_Type.eq('FULFILLMENT')];self.assertAlmostEqual(demand.Requested_Qty.sum(),8.);self.assertAlmostEqual(demand.Fulfilled_Qty.sum(),8.)
    def test_missing_customer_duration_blocks_without_inherited_defaults(self):
        f=direct_frames();f['client_lead_time_rules']=pd.DataFrame()
        with self.assertRaises(SimulationInputError):direct(**f)
    def test_explicit_zero_supplier_duration_orders_before_receipt(self):
        f=direct_frames();f['supplier_routes']['Lead_Time_Days']=0.;f['inventory_policy']['Replenishment_Lead_Time_Days']=0.;e=direct(**f)
        row=e.direct_plan.iloc[0].to_dict();e.env=SimpleNamespace(now=row['Demand_Day']);e.apply_supplier_order(row);e.apply_supplier_receipt(row)
        self.assertEqual(e.inventory[('P1',row['Hub_ID'])].on_order,0.)

class OrchestrationAndSafeguardTests(BaseCase):
    def test_failed_requested_refresh_does_not_fall_back_to_frozen_workload(self):
        from compliance.pipeline import Pipeline
        result=Pipeline(self.repo).run(package_id=self.a,mode='run',forecast_request={'job_spec_id':'0'*64,'authorization_id':'0'*64})
        self.assertEqual(result['stages']['workload']['reason'],'FORECAST_REFRESH_DEPENDENCY_UNAVAILABLE');self.assertEqual(result['stages']['numerical_simulation']['status'],'BLOCKED')
    def test_cost_invalid_identity_basis_and_overflow_are_unavailable(self):
        from compliance.evidence import cost_total,COMPONENTS
        rows=[dict(expense_id=k,component=k,amount=1.,currency='PHP',period='2026',scope='TEST',status='VERIFIED',source_hash=SOURCE) for k in COMPONENTS]
        bad=copy.deepcopy(rows);bad[0]['includes_expense_ids']='invoice';self.assertEqual(cost_total(bad,period='2026',scope='TEST')['status'],'NOT_READY')
        bad=copy.deepcopy(rows);bad[0]['amount_basis']='PER_KG_RATE';self.assertIsNone(cost_total(bad,period='2026',scope='TEST')['total_logistics_cost'])
        for row in rows:row['amount']=1e308
        self.assertIsNone(cost_total(rows,period='2026',scope='TEST')['total_logistics_cost'])
    def test_duplicate_criterion_or_changed_direction_cannot_normalize(self):
        from tests.test_compliance import CostAndDecisionTests
        from compliance.decision import compare
        a,b,rule=CostAndDecisionTests.decision_inputs(self)
        rule['items'].append(copy.deepcopy(rule['items'][0]))
        with self.assertRaises(StagingError):compare(a,b,rule)
        rule['items'].pop();rule['items'][0]['direction']='HIGHER'
        with self.assertRaises(StagingError):compare(a,b,rule)
    def test_october_prefix_rules_do_not_consume_future_flags(self):
        from compliance.cutoff_audit import prefix_check
        def row(day,factor,flag):return dict(invoice_date=day,is_invoice_cancelled=0,invoice_item_id='P',uom_code='PC',uom_base='PC',invoice_item_quantity=1.,uom_qty=factor,invoice_item_quantity_uom_item_base=factor,Forecast_Eligible_Flag=flag)
        a=prefix_check([row('2025-09-01',1.,False),row('2025-10-01',2.,True),row('2025-12-01',100.,True)])
        self.assertEqual(a['raw_prefix_usable_rows'],1);self.assertEqual(a['raw_target_compatible_rows'],0);self.assertFalse(a['full_year_flags_consumed'])
class DirectAdapterTests(BaseCase):
    def test_actual_runner_selects_direct_engine_and_never_reuses_legacy_cost(self):
        from services.staging_run_context import RunContext
        from analytics.simulation import runner
        wid,_=self.workload();w=self.repo.get('workload',wid);context=RunContext(self.settings,'direct_fixture',1,self.a,wid,w['demand_workload_hash'])
        fake=Mock();fake.simulation_horizon_days=14.;fake.run.return_value=(pd.DataFrame(),pd.DataFrame())
        args=dict(context=context,scenario='DECENTRALIZED',demand=pd.DataFrame(),policy=pd.DataFrame(),hub_map=pd.DataFrame(),client_lead_time_rules=pd.DataFrame(),product_master=pd.DataFrame(),route_master=pd.DataFrame(),operating_cost_reference=pd.DataFrame(),assumption_register=pd.DataFrame(),inbound_cost_reference=pd.DataFrame(),two_go_rates=pd.DataFrame(),two_go_land_map=pd.DataFrame(),two_go_port_cluster_map=pd.DataFrame(),shipping_weights=pd.DataFrame(),allow_provisional_customer_transport=False,random_seed=42,workload_hash=w['demand_workload_hash'],supplier_routes=pd.DataFrame())
        with patch('compliance.direct_engine.DirectHubSimulation',return_value=fake) as engine,patch.object(runner,'build_cost_summary',side_effect=AssertionError('Old topology costs cannot be reused')):
            result=runner.run_one(**args)
        engine.assert_called_once();self.assertEqual(result['TLC_Status'],'NOT_READY');self.assertIsNone(result['_COST_FRAME'].iloc[0].Total_Logistics_Cost)
    def test_direct_workload_keeps_dust_and_rejects_silent_exclusions(self):
        f=direct_frames();f['demand']['Regional_Forecast_Qty']=1e-12;e=direct(**f);self.assertEqual(len(e.demand),2);self.assertGreater(e.direct_plan.Quantity.sum(),0.)
        f=direct_frames();f['demand'].loc[0,'Simulation_Eligible_Flag']=False
        with self.assertRaises(SimulationInputError):direct(**f)
    def test_refreshed_forecast_is_new_package_and_prepared_scope_not_frozen_substitute(self):
        from compliance.refresh import record
        from compliance.pipeline import Pipeline
        from tests.test_compliance import WeeklyRefreshTests
        from services.scenario_repository import canonical,identity
        spec={'transactions_artifact':self.repo.blob(canonical(WeeklyRefreshTests.rows(self)).encode()),'configuration':WeeklyRefreshTests.spec(self)}
        spec['configuration']['source_hashes']=[self.repo.blob(b'TEST_SOURCE')];src=self.root/'sources';(src/'refresh.json').write_text(canonical(spec));(src/'auth.json').write_text(canonical({'spec_id':identity(spec),'authorized_by':'TEST_ONLY','purpose':'ISOLATED_EXPERIMENTAL_WEEKLY_REFRESH'}))
        request=record(self.repo,src/'refresh.json',src/'auth.json',attest_recorded=True);request['model_for_workload']='SARIMA'
        original=self.repo.get('package',self.a)
        with patch('compliance.refresh.fit_horizon',return_value=[4.,5.]):result=Pipeline(self.repo).run(package_id=self.a,mode='run',forecast_request=request)
        self.assertEqual(result['stages']['workload']['status'],'COMPLETED',result)
        self.assertNotEqual(result['stages']['workload']['package_id'],self.a)
        self.assertEqual(self.repo.get('package',self.a),original);self.assertEqual(result['stages']['numerical_simulation']['status'],'BLOCKED')

class ApprovedAdapterIntegrationTests(BaseCase):
    def setup_network(self):
        from tests.final_support import promoted,permit
        from compliance.network_contract import record_spec,record_signoff
        from services.scenario_execution_contract import record_permit
        f=direct_frames()
        self.ref_ids['lead_times']=self.repo.blob(f['client_lead_time_rules'].to_csv(index=False).encode())
        mapping=self.refs['hub_map'].copy();mapping['Mapping_Status']='APPROVED';self.ref_ids['hub_map']=self.repo.blob(mapping.to_csv(index=False).encode())
        self.a=self.make_package('TEST_DIRECT_BOUND',1)
        out,c,_=promoted(self)
        spec={'workload_id':out['workload_id'],'package_id':self.a,'model_version':'ADVISER_DIRECT_HUB_V1','customer_model':'EXISTING_GEOGRAPHY_PROXY_V1','profile_refs':{'policy':self.repo.blob(f['inventory_policy'].to_csv(index=False).encode()),'supplier_routes':self.repo.blob(f['supplier_routes'].to_csv(index=False).encode())}}
        src=self.root/'sources';path=src/'network.json';path.write_text(json.dumps(spec));sid=record_spec(self.repo,path);signoffs=[]
        for role in ['DATA_OWNER','ADVISER']:
            path=src/(role+'_network.json');path.write_text(json.dumps({'network_spec_id':sid,'role':role,'approved_by':'SYNTHETIC_TEST_ONLY','status':'APPROVED','accepted_model_version':'ADVISER_DIRECT_HUB_V1'}))
            signoffs.append(record_signoff(self.repo,path,attest_recorded=True))
        permit(self,out);path=src/'permit.json';auth=json.loads(path.read_text());auth.update(network_spec_id=sid,network_signoff_ids=signoffs);path.write_text(json.dumps(auth));pid=record_permit(self.repo,path,attest_authorized=True)
        return out,c,sid,signoffs,pid
    def test_real_enqueue_and_mock_worker_publish_bound_network_and_marts(self):
        from services.saved_simulation_service import SavedSimulationService
        from services.staging_worker import perform_one
        from compliance.pipeline import Pipeline
        out,c,sid,signoffs,pid=self.setup_network();svc=SavedSimulationService(self.repo)
        request={'workload_id':out['workload_id'],'approval_id':out['approval_id'],'permit_id':pid,'network_spec_id':sid,'network_signoff_ids':signoffs,'seed':42,'idempotency_key':'directmock'}
        svc.enqueue(**request);done=perform_one(self.repo,lambda repo,job:self.payload(job));self.assertEqual(done['status'],'COMPLETED',done)
        result=self.repo.get('result',done['result_id']);self.assertEqual(result['network_model_version'],'ADVISER_DIRECT_HUB_V1');self.assertIn('network/policy',result['input_artifacts']);self.assertEqual(result['evidence_origin'],'MOCK_TEST_ONLY')
        # Actual pipeline adapters consume the completed mock result; no mock becomes live evidence.
        pipeline=Pipeline(self.repo);run=pipeline.run(package_id=self.a,mode='run',simulation_request=request)
        self.assertEqual(run['status'],'COMPLETED',run)
        self.assertEqual(len(pipeline.marts.versions('kpi')),1);self.assertEqual(len(pipeline.marts.versions('dss')),1)
        self.assertEqual(svc.jobs.get(done['id'])['result_id'],done['result_id'])
    def test_network_signoff_or_quantity_tampering_blocks_enqueue(self):
        from services.saved_simulation_service import SavedSimulationService
        out,c,sid,signoffs,pid=self.setup_network()
        with self.assertRaises(StagingError):SavedSimulationService(self.repo).enqueue(out['workload_id'],out['approval_id'],42,'wrong',permit_id=pid,network_spec_id=sid,network_signoff_ids=signoffs[::-1])
        spec=self.repo.get('network_spec',sid);self.repo.artifact(spec['profile_refs']['policy']).write_text('tampered')
        with self.assertRaises(StagingError):SavedSimulationService(self.repo).enqueue(out['workload_id'],out['approval_id'],42,'bad',permit_id=pid,network_spec_id=sid,network_signoff_ids=signoffs)

class InvalidNetworkAPITests(BaseCase):
    setup_network=ApprovedAdapterIntegrationTests.setup_network
    def test_missing_duration_is_domain_block_not_http500(self):
        from services.scenario_package import frame
        out,c,sid,signoffs,pid=self.setup_network();spec=self.repo.get('network_spec',sid)
        refs={k:frame(self.repo.artifact(v).read_bytes()) for k,v in spec['profile_refs'].items()};refs['supplier_routes'].loc[1,'Lead_Time_Days']=None
        request={'workload_id':out['workload_id'],'approval_id':out['approval_id'],'permit_id':pid,'network_spec_id':sid,'network_signoff_ids':signoffs,'seed':42,'idempotency_key':'blocked_missing_duration'}
        with patch('compliance.network_contract.validate',return_value=(spec,refs)),self.client() as client:
            r=client.post('/api/staging/v1/simulation-jobs',json=request)
        self.assertEqual(r.status_code,409,r.text);self.assertEqual(r.json()['detail']['code'],'DIRECT_NETWORK_INPUTS_BLOCKED')
