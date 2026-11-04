"""Matched engineering sensitivity uses the inherited What-If engine, never company inputs."""
import copy,json,tempfile,math
from pathlib import Path
from itertools import product
from governed.adapter import Adapter,identity,canonical,sha,KPI_CODES
from governed.fixtures import build
from governed.service import PACKAGE,authorize
from governed.engine_bridge import PairedExperimentEngine
from research.engine import ResearchFixtureEngine
import pandas as pd
from governed.metrics import compute
from research.accounting import from_governed,capacity
from research.evidence import status as forecast_status

# Explicit exploratory model ranges, not company confidence intervals.
RANGES={'opening_days':[30,60,90],'regional_supplier_days':[45,60,75],'transport_cost_multiplier':[.75,1,1.25],'holding_rate':[.1,.2,.3],'handling_minutes':[5,10,20],'capacity_teams':[1,2,3],'other_facility_ratio':[.1,.25,.4],'safety_stock_days':[0,7,14],'release_cadence_days':[1,7,14],'customer_lead_multiplier':[.75,1,1.25],'handling_payroll_multiplier':[.75,1,1.25]}
def design():
 ref={k:v[1] for k,v in RANGES.items()};ref.update(safety_stock_days=0,release_cadence_days=1);cases={'REFERENCE':ref}
 for k,values in RANGES.items():
  for label,v in [('LOWER',values[0]),('HIGHER',values[2])]:cases[k+'_'+label]=dict(ref,**{k:v})
 for a,b in [('opening_days','regional_supplier_days')]:
  for x,y in product([RANGES[a][0],RANGES[a][2]],[RANGES[b][0],RANGES[b][2]]):cases[f'COMBINED_{a}_{x}_{b}_{y}']=dict(ref,**{a:x,b:y})
 return dict(schema='RESEARCH_SENSITIVITY_DESIGN_V1',cases=cases,ranges=RANGES,range_class='EXPLORATORY_NOT_PROBABILISTIC',policy_semantics={'safety_stock_days':'Additional first-N-calendar-day demand exposure as modeled opening buffer; not an observed safety stock or stochastic service target','release_cadence_days':'Earlier release-calendar batching; separate forecast cohorts retained','handling_payroll_multiplier':'Scales payroll only; no duplicate variable handling labor charge'},execution='ENGINEERING_DEMO_ONLY',company_execution='DENIED')

def compare(a,b):
 if a['demand_hash']!=b['demand_hash'] or a['boundary_hash']!=b['boundary_hash'] or a['period_days']!=b['period_days']:raise ValueError('COMPARISON_WORKLOAD_BOUNDARY_OR_PERIOD_MISMATCH')
 out=[];directions={'TOTAL_LOGISTICS_COST':-1,'LEAD_TIME':-1,'DELIVERY_SERVICE_LEVEL_OTIF':1,'STOCKOUT_OCCURRENCE':-1,'ORDER_FULFILLMENT_RATE':1,'PRODUCT_AVAILABILITY':1}
 for code in KPI_CODES:
  x=a['metrics'].get(code);y=b['metrics'].get(code);ok=x is not None and y is not None
  if ok and (not math.isfinite(x) or not math.isfinite(y)):raise ValueError('NONFINITE_COMPARISON')
  delta=y-x if ok else None
  favored=None if not ok or code not in directions or abs(delta)<1e-9 else 'DECENTRALIZED' if delta*directions[code]>0 else 'CENTRALIZED'
  out.append(dict(code=code,centralized=x,decentralized=y,absolute_difference=delta,percentage_difference=None if not ok or x==0 else 100*delta/abs(x),favored=favored,missing_result=not ok))
 preferences={x['favored'] for x in out if x['favored']}
 # Pareto only, never weighted redistribution or a forced cost/service tradeoff.
 preference=next(iter(preferences)) if len(preferences)==1 and all(not x['missing_result'] for x in out) else None
 return dict(kpis=out,conditional_pareto_preference=preference,overall_weighted_score=None,final_network_recommendation=None,method='EXPLICIT_UNWEIGHTED_PARETO_DIAGNOSTIC_NOT_FINAL_DSS_SELECTION')

def validate_fixture_events(t,engine,events,snapshot):
 if not events.Simulation_Day.is_monotonic_increasing:raise ValueError('EVENT_ORDER')
 if len(engine._orders)!=len(engine.direct_plan) or len(engine._receipts)!=len(engine.direct_plan):raise ValueError('SHIPMENT_DUPLICATION_OR_LOSS')
 received=events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')].groupby(['Product_ID','Hub_ID']).Quantity.sum()
 issued=events[events.Event_Type.isin(['FULFILLMENT','BACKORDER_FULFILLMENT'])].groupby(['Product_ID','Hub_ID']).Quantity.sum()
 initial=t.frames['inventory_policy'].set_index(['Product_ID','Hub_ID']).Initial_Inventory
 for x in snapshot.to_dict('records'):
  key=(x['Product_ID'],x['Hub_ID'])
  if abs(initial[key]+received.get(key,0)-issued.get(key,0)-x['Final_On_Hand'])>1e-8 or x['Final_On_Hand']<0 or x['Final_On_Order']>1e-8 or x['Final_Backorders']>1e-8:raise ValueError('RESEARCH_STOCK_BALANCE')

def apply_fixture_overlay(t,params,root):
 if t.lineage['company_workload'] is not False or not set(t.products)<= {'ENG-P1','ENG-P2'}:raise ValueError('RESEARCH_OVERLAY_FIXTURE_ONLY')
 t=copy.deepcopy(t)
 # Forecast-offset replenishment remains inherited; opening buffer is a separate modeled policy.
 days=params['safety_stock_days']
 allocation=pd.read_csv(root/t.config['scopes'][t.scope]['network_projection']['allocation']['path'],float_precision='round_trip')
 start=pd.Timestamp(t.config['runtime']['start']);selected=allocation[(pd.to_datetime(allocation.Forecast_Week)-start).dt.days.lt(days)]
 buffer=selected.groupby(['Product_ID','Effective_Hub']).Projected_Quantity.sum()
 for idx,row in t.frames['inventory_policy'].iterrows():t.frames['inventory_policy'].loc[idx,'Initial_Inventory']+=float(buffer.get((row.Product_ID,row.Hub_ID),0))
 mult=params['customer_lead_multiplier']
 for col in ['Min_Lead_Time_Days','Max_Lead_Time_Days','Expected_Lead_Time_Days']:t.frames['client_lead_time_rules'][col]*=mult
 for key in ['customer_days_manila','customer_days_regional']:t.values[key]*=mult
 t.config['assumptions']['P09_CUSTOMER_TRANSIT']['value']={k:[x*mult for x in v] for k,v in t.config['assumptions']['P09_CUSTOMER_TRANSIT']['value'].items()}
 pay=t.config['assumptions']['P21_PAYROLL']['value'];t.config['assumptions']['P21_PAYROLL']['value']={k:v*params['handling_payroll_multiplier'] for k,v in pay.items()}
 t.config['assumptions']['P22_MANILA_PAYROLL']['value']*=params['handling_payroll_multiplier']
 t.lineage['profile_id']=identity(dict(base=t.lineage['profile_id'],fixture_overlay=params));t.values['research_fixture_parameters']=params
 return t

def run(body,state_root):
 if set(body)!={'execution_class','acknowledge_fixture','seed','scope','cases'}:raise ValueError('SENSITIVITY_SCHEMA')
 authorize({k:v for k,v in body.items() if k!='cases'})
 chosen=body['cases'];cases=design()['cases']
 if not isinstance(chosen,list) or not 1<=len(chosen)<=len(cases) or len(set(chosen))!=len(chosen) or not set(chosen)<=set(cases):raise ValueError('SENSITIVITY_CASES')
 parent=Path(state_root)/'research-fixtures';parent.mkdir(parents=True,exist_ok=True);results=[]
 with tempfile.TemporaryDirectory(dir=parent) as folder:
  adapter=build(folder,PACKAGE);base=json.loads((adapter.root/'SENSITIVITY_PROFILES.json').read_text());base['profiles'].update({k:{p:v for p,v in cases[k].items() if p not in ['safety_stock_days','release_cadence_days','customer_lead_multiplier','handling_payroll_multiplier']} for k in chosen if k!='REFERENCE'});p=adapter.root/'SENSITIVITY_PROFILES.json';p.write_bytes(canonical(base))
  for net in ['CENTRALIZED','DECENTRALIZED']:
   cp=adapter.root/(net+'_EXPERIMENT_PROFILE.json');c=json.loads(cp.read_text());c['sensitivity']['sha256']=sha(p);c['configuration_id']=identity({k:v for k,v in c.items() if k!='configuration_id'});cp.write_bytes(canonical(c))
  for case in chosen:
   pair=[]
   for net in ['CENTRALIZED','DECENTRALIZED']:
    t=adapter.load(net,body['scope'],case);t=apply_fixture_overlay(t,cases[case],adapter.root);refs=copy.deepcopy(t.frames);refs['supplier_routes']['Status']='APPROVED'
    engine=ResearchFixtureEngine(scenario=net,whatif_values=t.values,demand=t.demand,random_seed=body['seed'],release_cadence_days=cases[case]['release_cadence_days'],**refs);events,snap=engine.run();validate_fixture_events(t,engine,events,snap);m=compute(events,snap,t,cost_boundary_approved=body['scope']=='COSTED476');ledger=from_governed(m,t,events,snap)
    pair.append(dict(network=net,profile_id=t.lineage['profile_id'],demand_hash=t.lineage['engine_demand_sha256'],boundary_hash=ledger['reconciliation']['boundary_hash'],period_days=t.values['evaluation_horizon_days'],metrics={x['code']:x['value'] for x in m['kpis']},kpi_statuses={x['code']:'CALCULATED' if x['value'] is not None else 'PARTIAL' if 'PARTIAL' in x['status'] else 'UNAVAILABLE' for x in m['kpis']},cost=ledger,capacity=capacity('REPORT_ONLY_CAPACITY',m['resource']['consumption'],m['resource']['capacity_time_denominator'])))
   results.append(dict(case=case,parameters=cases[case],networks=pair,comparison=compare(*pair)))
 preferences={x['comparison']['conditional_pareto_preference'] for x in results};changed=len(preferences)>1
 from services.staging_run_context import code_environment
 result=dict(code_environment=code_environment(),schema='RESEARCH_SENSITIVITY_RESULT_V1',evidence_origin='ENGINEERING_DEMONSTRATION_NOT_COMPANY',scope=body['scope'],seed=body['seed'],results=results,robustness=dict(preference_changes=changed,conditions={x['case']:x['comparison']['conditional_pareto_preference'] for x in results},interpretation='Conditional per-KPI differences; ties/tradeoffs/missing inputs imply no defensible preference. No probability claims.'),company_execution=False,forecast_evidence=forecast_status('A'))
 result['result_id']=identity(result);return result
