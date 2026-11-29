"""Fixed disposable SKU identities: no MedTek forecast can be substituted."""
import pandas as pd
from services.scenario_repository import identity
FIXTURE_ID='ENGINEERING_TWO_WEEK_V1'
def ledger():
 rows=[]
 for week in ['2026-01-04','2026-01-11']:
  for sku,region,q in [('ENG-P1','NCR',5.),('ENG-P1','MINDANAO',10.),('ENG-P1','NORTH VISAYAS',8.),('ENG-P2','NCR',2.),('ENG-P2','NORTH VISAYAS',4.)]:
   rows.append(dict(Product_ID=sku,Region=region,Forecast_Week=week,Regional_Forecast_Qty=q,Simulation_Eligible_Flag=True,Base_UOM='PC'))
 rows += [dict(Product_ID='ENG-P1',Region='INTERCO',Forecast_Week='2026-01-04',Regional_Forecast_Qty=3.,Simulation_Eligible_Flag=False,Base_UOM='PC'),dict(Product_ID='ENG-P2',Region='UNKNOWN_REGION',Forecast_Week='2026-01-04',Regional_Forecast_Qty=2.,Simulation_Eligible_Flag=False,Base_UOM='PC')]
 return pd.DataFrame(rows)
def mapping():
 return pd.DataFrame([dict(Scenario='DECENTRALIZED',Region=r,Primary_Hub=h,Allocation_Share=s,Active_Flag=True,Mapping_Status='APPROVED') for r,h,s in [('NCR','MANILA',1.),('NORTH VISAYAS','CEBU',1.),('MINDANAO','CDO',.4),('MINDANAO','DAVAO',.6)]])
def frames(v):
 policies=[];routes=[]
 for n in ['CENTRALIZED','DECENTRALIZED']:
  for product in ['ENG-P1','ENG-P2']:
   hubs=['MANILA']+([h for h in ['CEBU','CDO','DAVAO'] if v['stock_'+h.lower()]] if n=='DECENTRALIZED' and product=='ENG-P1' else [])
   for h in hubs:
    days=v['supplier_days_'+h.lower()];kind='manila' if h=='MANILA' else 'regional'
    policies.append(dict(Scenario=n,Product_ID=product,Hub_ID=h,Base_UOM='PC',Initial_Inventory=v['opening_inventory_units'],Initial_On_Order=0.,Initial_Backorder=0.,Policy_Ready_Flag=True,Required_Policy_Flag=True,Replenishment_Source='SUPPLIER_DIRECT',Replenishment_Lead_Time_Days=days,Lead_Time_Source='ENGINEERING_MODELED_NOT_MEDTEK'))
    routes.append(dict(Scenario=n,Product_ID=product,Hub_ID=h,Origin='SUPPLIER',Lead_Time_Days=days,Transport_Mode=v['supplier_mode_'+kind],Source_SHA256=identity(v),Status='APPROVED'))
 rules=[]
 for movement,kind in [('MANILA_TO_CUSTOMER','manila'),('SATELLITE_TO_CUSTOMER','regional')]:
  days=v['customer_days_'+kind]
  for mode in ['AIR','LAND','SEA']:rules.append(dict(Movement_Class=movement,Transport_Mode=mode,Min_Lead_Time_Days=days,Max_Lead_Time_Days=days,Expected_Lead_Time_Days=days,Distribution='FIXED',Direct_Model_Use_Flag=True,Source='ENGINEERING_MODELED_NOT_MEDTEK'))
 return dict(inventory_policy=pd.DataFrame(policies),supplier_routes=pd.DataFrame(routes),client_lead_time_rules=pd.DataFrame(rules),hub_region_map=mapping())
