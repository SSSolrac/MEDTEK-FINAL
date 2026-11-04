"""Prepared-schema miniature fixtures. Never copies company demand into an engine."""
from pathlib import Path
import json,copy,shutil
import pandas as pd
from governed.adapter import identity,sha,canonical,Adapter,SCOPES
from whatif.fixtures import ledger,mapping

def build(root,prepared):
 root=Path(root);root.mkdir(parents=True,exist_ok=True);i=root/'inputs';i.mkdir(exist_ok=True);(i/'references').mkdir(exist_ok=True)
 # Parameter metadata are schema-compatible; all amounts are synthetic/reference-model tests.
 original=json.loads((Path(prepared)/'CENTRALIZED_EXPERIMENT_PROFILE.json').read_text())
 for name in ['assumptions','base_uom_evidence','inbound','routes','satellite_policy','shares','shipping_weights','two_go_land_map','two_go_port_map','two_go_rates','lead_times','operating_costs']:
  shutil.copyfile(Path(prepared)/'inputs/references'/(name+'.csv'),i/'references'/(name+'.csv'))
 full=ledger();full.loc[full.Product_ID.eq('ENG-P2'),'Base_UOM']='BOX';full['Region_Scope']=full.Region.map(lambda x:'NON_GEOGRAPHIC' if x=='INTERCO' else 'UNKNOWN' if x=='UNKNOWN_REGION' else 'GEOGRAPHIC');full['Simulation_Eligible_Flag']=False
 # Matching full forecast preserves excluded quantities on both fake products.
 forecast=full.groupby(['Product_ID','Forecast_Week'],as_index=False).Regional_Forecast_Qty.sum().rename(columns={'Regional_Forecast_Qty':'Forecast_Qty'})
 full.to_csv(i/'FULL_DEMAND_LEDGER.csv',index=False);forecast.to_csv(i/'SCENARIO_A_FORECAST.csv',index=False)
 master=pd.DataFrame([dict(Product_ID='ENG-P1',UOM='PC',Physical_Product_Flag=True),dict(Product_ID='ENG-P2',UOM='BOX',Physical_Product_Flag=True)]);master.to_csv(i/'references/master.csv',index=False)
 hm=mapping();central=pd.DataFrame([dict(Scenario='CENTRALIZED',Region=x,Primary_Hub='MANILA',Allocation_Share=1.,Active_Flag=True,Mapping_Status='METHODOLOGY_LOCKED') for x in full[full.Region_Scope.eq('GEOGRAPHIC')].Region.unique()]);hm=pd.concat([central,hm],ignore_index=True);hm.to_csv(i/'references/hub_map.csv',index=False)
 policies=[]
 for n in ['CENTRALIZED','DECENTRALIZED']:
  for sku in ['ENG-P1','ENG-P2']:
   for hub in ['MANILA']+(['CEBU','CDO','DAVAO'] if n=='DECENTRALIZED' and sku=='ENG-P1' else []):policies.append(dict(Scenario=n,Product_ID=sku,Hub_ID=hub,Required_Policy_Flag=True,Policy_Ready_Flag=True))
 pd.DataFrame(policies).to_csv(i/'references/policy.csv',index=False)
 def ref(p):return dict(path=str(p.relative_to(root)),sha256=sha(p))
 reg=pd.read_csv(Path(prepared)/'SIMULATION_ASSUMPTION_REGISTER.csv');reg['Source']='SYNTHETIC_MINIATURE_PARAMETER_CONTRACT_TEST';reg['Evidence_Class']='HYPOTHETICAL_MODEL';reg.to_csv(root/'SIMULATION_ASSUMPTION_REGISTER.csv',index=False)
 shutil.copyfile(Path(prepared)/'SENSITIVITY_PROFILES.json',root/'SENSITIVITY_PROFILES.json')
 for network in ['CENTRALIZED','DECENTRALIZED']:
  c=copy.deepcopy(original);c['network']=network;c['active_hubs']=['MANILA'] if network=='CENTRALIZED' else ['MANILA','CEBU','CDO','DAVAO'];c['edges']=[['SUPPLIER',h] for h in c['active_hubs']]+[[h,'CUSTOMERS'] for h in c['active_hubs']]
  for x in c['assumptions'].values():x['evidence_class']='HYPOTHETICAL_MODEL'
  c['forecast_file']=ref(i/'SCENARIO_A_FORECAST.csv');c.pop('sensitivity_forecast',None);c['forecast']['forecast_artifact']=c['forecast_file']['sha256'];c['forecast']['package_id']='SYNTHETIC_SCHEMA_FIXTURE';c['forecast']['statistics'].update(products=2,weekly_records=4,quantity=63.,first_week='2026-01-04',last_week='2026-01-11')
  c['forecast']['references']={p.stem:sha(p) for p in (i/'references').glob('*.csv')};c['accounting'].update(all_rows=ref(i/'FULL_DEMAND_LEDGER.csv'),total_products=2,total_quantity=63.)
  c['routing'].update(mapping=ref(i/'references/hub_map.csv'),stocking_intent=ref(i/'references/policy.csv'));c['assumption_register']=ref(root/'SIMULATION_ASSUMPTION_REGISTER.csv');c['sensitivity']=ref(root/'SENSITIVITY_PROFILES.json');c['scopes']={}
  for scope,skus in [('FLOW549',['ENG-P1','ENG-P2']),('COSTED476',['ENG-P1'])]:
   d=full[full.Region_Scope.eq('GEOGRAPHIC')&full.Product_ID.isin(skus)].copy();d.to_csv(i/(scope+'_DEMAND.csv'),index=False)
   acct=full.copy();acct['Proposed_Scope_Member']=acct.Region_Scope.eq('GEOGRAPHIC')&acct.Product_ID.isin(skus);acct['Execution_Authorized']=False;acct.to_csv(i/(scope+'_FULL_ACCOUNTING.csv'),index=False)
   products=[dict(Product_ID=sku,Base_UOM='PC' if sku=='ENG-P1' else 'BOX',Unit_Cost_PHP=10. if sku=='ENG-P1' else None,Unit_Weight_KG=.25 if sku=='ENG-P1' else None,Cost_Provenance='SYNTHETIC_FIXTURE',Weight_Client_Validated=False,Execution_Authorized=False) for sku in skus];(i/(scope+'_PRODUCT_INPUTS.json')).write_bytes(canonical(products))
   local=[p for p in policies if p['Scenario']==network and p['Product_ID'] in skus];stock={(p['Product_ID'],p['Hub_ID']) for p in local};alloc=[]
   for x in d.to_dict('records'):
    for m in hm[hm.Scenario.eq(network)&hm.Region.eq(x['Region'])].to_dict('records'):
     h=m['Primary_Hub'] if (x['Product_ID'],m['Primary_Hub']) in stock else 'MANILA'
     alloc.append(dict(Network=network,Product_ID=x['Product_ID'],Forecast_Week=x['Forecast_Week'],Region=x['Region'],Effective_Hub=h,Projected_Quantity=x['Regional_Forecast_Qty']*m['Allocation_Share'],Manila_Fallback=h!=m['Primary_Hub'],Executable=False))
   a=pd.DataFrame(alloc);a.to_csv(i/(scope+'_'+network+'_ALLOCATION.csv'),index=False);opening=[]
   for p in local:
    q=a[a.Product_ID.eq(p['Product_ID'])&a.Effective_Hub.eq(p['Hub_ID'])].Projected_Quantity.sum();opening.append(dict(Product_ID=p['Product_ID'],Hub_ID=p['Hub_ID'],Base_UOM='PC' if p['Product_ID']=='ENG-P1' else 'BOX',Observed_Opening_Inventory=None,Model_Opening_30D=q,Model_Opening_60D=q,Model_Opening_90D=q,Model_Initial_On_Order=0,Model_Initial_Backorder=0,Execution_Authorized=False))
   pd.DataFrame(opening).to_csv(i/(scope+'_'+network+'_OPENING.csv'),index=False)
   c['scopes'][scope]=dict(products=skus,product_count=len(skus),regional_week_rows=len(d),quantity=float(d.Regional_Forecast_Qty.sum()),approval='NOT_APPROVED',actual_admitted_quantity=None,demand=ref(i/(scope+'_DEMAND.csv')),accounting=ref(i/(scope+'_FULL_ACCOUNTING.csv')),product_inputs=ref(i/(scope+'_PRODUCT_INPUTS.json')),network_projection=dict(allocation=ref(i/(scope+'_'+network+'_ALLOCATION.csv')),opening=ref(i/(scope+'_'+network+'_OPENING.csv'))))
  c.pop('configuration_id',None);c['configuration_id']=identity(c);(root/(network+'_EXPERIMENT_PROFILE.json')).write_bytes(canonical(c))
 return Adapter(root,fixture=True)
