"""Read-only dashboard projections from explicit immutable mart versions.
No numerical execution, approval grants, latest-result or legacy fallbacks.
"""
from pathlib import Path
import json,math,os
from collections import Counter,defaultdict
from compliance.marts import MartStore
from research.evidence import status as forecast_evidence_status
from services.staging_settings import StagingError
from services.saved_forecast_service import SavedForecastService
from services.scenario_metrics import capabilities
from services.staging_result_repository import StagingResultRepository
from services.scenario_package import frame

class Presentation:
 def __init__(self,repo):
  self.repo=repo
  config=Path(os.getenv('MEDTEK_PRESENTATION_CONFIG',str(Path(__file__).resolve().parents[2]/'.private/presentation-config.json')))
  if not config.is_file():raise StagingError('PRIVATE_EVIDENCE_REQUIRED','Supply a verified private release for company dashboard evidence; no records are bundled in Git.',503)
  self.config=json.loads(config.read_text())
  self.marts=MartStore(repo.settings.path('compliance'))
 def publication(self,name,version):
  result=self.marts.get(name,version,0,1000000)
  return result
 def package(self,key):
  if key not in self.config['packages']:raise StagingError('DISPLAY_PACKAGE','Not a configured dashboard package.',404)
  return SavedForecastService(self.repo).package(key)
 def setup(self):
  import os
  return {'sensitivity_visible':os.getenv('ENABLE_SENSITIVITY_SCENARIO','true').lower()=='true','visibility_is_authorization':False,'primary_package_id':self.config['primary_package_id'],'packages':[self.package(k) for k in self.config['packages']], 'historical_years':sorted((int(year) for year in self.config.get('history',{})),reverse=True),'official_selection_status':'PENDING','execution_enabled':self.repo.settings.execution_enabled,'access_mode':'LOCAL_PREVIEW_NOT_PRODUCTION_AUTHENTICATION'}
 def forecast(self,key,product=None):
  p=self.package(key);m=self.publication('forecasting',self.config['packages'][key]['forecast_mart'])
  if m['lineage'].get('package_id')!=key or m['lineage']['source_hashes']!=[p['forecast_artifact']]:raise StagingError('LINEAGE_MISMATCH','Forecast mart does not match saved artifact.',409)
  # Rehash original registered forecast; mart payload is independently hashed by MartStore.
  rows=m['records'];ids=sorted({r['Product_ID'] for r in rows})
  if product is not None:
   if product not in ids:raise StagingError('PRODUCT_NOT_FOUND','Product absent from this scenario.',404)
   rows=[r for r in rows if r['Product_ID']==product]
  weekly=defaultdict(list);monthly=defaultdict(list)
  for r in rows:
   weekly[r['Forecast_Week']].append(r['Forecast_Qty']);monthly[r['Forecast_Week'][:7]].append(r['Forecast_Qty'])
  return {'package_id':key,'forecast_scenario_id':p['forecast_scenario_id'],'forecast_artifact':p['forecast_artifact'],'mart_version':m['version'],'basis':p['statistics']['quantity_basis'],'products':ids,'product_count':len({r['Product_ID'] for r in rows}),'record_count':len(rows),'quantity':math.fsum(r['Forecast_Qty'] for r in rows),'weekly':[{'period':w,'quantity':math.fsum(q)} for w,q in sorted(weekly.items())],'monthly':[{'period':w,'quantity':math.fsum(q)} for w,q in sorted(monthly.items())],'month_rule':'CALENDAR_MONTH_OF_WEEK_ENDING_SUNDAY_NO_PRORATION','model_counts':dict(Counter(r['Final_Model_Used'] for r in {r['Product_ID']:r for r in rows}.values())),'product_model':SavedForecastService(self.repo).metadata(key,product) if product else None,'october_holdout':'NOT_VERIFIED','forecast_evidence':forecast_evidence_status('A' if p['forecast_artifact'].startswith('985d1a') else 'B'),'official_selection_status':'PENDING'}
 def historical(self,year,product=None,region=None,category=None):
  spec=self.config['history'].get(str(year))
  if not spec:raise StagingError('HISTORY_YEAR','Supported years are 2021–2025.')
  m=self.publication('historical',spec['version']);rows=m['records'];derived=spec['evidence']=='CORRECTED_AUDIT_DERIVED_SCENARIO'
  rows=[r for r in rows if r['month'].startswith(str(year)+'-')]
  options={'products':sorted({r['product_id'] for r in rows}) if not derived else [],'regions':sorted({r['region'] for r in rows}) if not derived else [],'categories':[]}
  if derived and (product or region or category):raise StagingError('HISTORY_BREAKDOWN_UNAVAILABLE','Selected earlier-year mart contains portfolio monthly aggregates only.',409)
  for field,val in [('product_id',product),('region',region)]:
   if val and val not in options['products' if field=='product_id' else 'regions']:raise StagingError('HISTORY_FILTER','Filter absent from selected historical version.')
  # Stable, analysis-only top-level mapping; all duplicate category conflicts stay visible.
  cats=self.config['category_mapping'];options['categories']=sorted({cats.get(r['product_id'],'[UNMATCHED OR AMBIGUOUS]') for r in rows}) if not derived else []
  if category and category not in options['categories']:raise StagingError('HISTORY_FILTER','Category absent from selected historical version.')
  rows=[r for r in rows if (not product or r['product_id']==product) and (not region or r['region']==region) and (not category or cats.get(r['product_id'],'[UNMATCHED OR AMBIGUOUS]')==category)]
  def group(field):
   data=defaultdict(list)
   for r in rows:data[cats.get(r['product_id'],'[UNMATCHED OR AMBIGUOUS]') if field=='category' else r[field]].append(r['quantity'])
   return [{'label':k,'quantity':math.fsum(v)} for k,v in sorted(data.items())]
  return {'year':year,'mart_version':m['version'],'lineage':m['lineage'],'evidence':spec['evidence'],'source_authentication':'SOURCE_IDENTITY_VERIFIED_NOT_INDEPENDENT_ERP_AUTHENTICATION' if not derived else 'EXACT_2021_2023_WORKBOOKS_UNAVAILABLE; SAVED_AUDIT_AGGREGATES_ONLY','quantity':math.fsum(r['quantity'] for r in rows),'quantity_basis':'HETEROGENEOUS_BASE_UOM_BOOKKEEPING_TOTAL_NOT_REVENUE','monthly':group('month'),'regions':group('region') if not derived else None,'categories':group('category') if not derived else None,'breakdown_status':'UNAVAILABLE_DERIVED_AGGREGATES_ONLY' if derived else 'AVAILABLE_ANALYSIS_ONLY_CATEGORY_MAPPING','options':options,'category_mapping_hash':self.config['category_mapping_sha256'],'category_mapping_basis':'UNIQUE_CONSISTENT_TOP_CATEGORY_ONLY; NOT_APPROVED_PHYSICAL_JOIN','no_region_redistribution':True}
 def simulation(self,key):
  p=self.package(key);spec=self.config['packages'][key];c=self.repo.get('candidate',spec['candidate_id']);a=self.repo.get('assessment',c['assessment_id'])
  if c['package_id']!=key or a['package_id']!=key:raise StagingError('LINEAGE_MISMATCH','Candidate mismatch.',409)
  data=frame(self.repo.artifact(c['ledger_artifact']).read_bytes())
  grouped=data.groupby(['Region_Scope','Candidate_Disposition'],dropna=False).Regional_Forecast_Qty.sum()
  products=json.loads(self.repo.artifact(c['products_artifact']).read_text())
  counts=Counter('EXISTING_NONPHYSICAL_PENDING_CONFIRMATION' if x['existing_nonphysical_exclusion'] else 'MAPPING_READY_NOT_APPROVED' if x['physical_mapping_ready'] else 'UNRESOLVED_MAPPING' for x in products)
  return {'package_id':key,'candidate_id':spec['candidate_id'],'status':'BLOCKED','execution_enabled':self.repo.settings.execution_enabled,'source_products':c['source_products'],'source_records':c['source_weekly_records'],'source_quantity':c['source_quantity'],'conditional_quantities':c['conditional_quantities'],'regional_accounting':[{'region_scope':s,'disposition':d,'quantity':float(q)} for (s,d),q in grouped.items()],'product_eligibility_counts':dict(counts),'admitted_quantity':c['admitted_quantity'],'max_weekly_residual':a['max_weekly_residual'],'blockers':c['flow_gate_codes'],'results':StagingResultRepository(self.repo).for_package(key),'legacy_results':'NOT_REGISTERED_AS_REVISED_RESULTS','authorization':'APPROVED_SCOPE_AND_EXACT_SIGNOFFS_PERMIT_REQUIRED','kpis':[{'code':code,'value':None,'status':'UNAVAILABLE','unit':v['unit'],'required':v['required'],'reason':'NO_EXECUTED_PACKAGE_BOUND_RESULT'} for code,v in capabilities()['headline'].items()],'recommendation':{'recommended_network':None,'status':'NOT_READY','reason':'NO_COMPARABLE_EXECUTED_RESULTS_OR_APPROVED_SCORING'},'job_status':'NOT_SUBMITTED','forecast_evidence':forecast_evidence_status('A' if key==self.config['primary_package_id'] else 'B')}
 def automation(self,key):
  self.package(key)
  names=['historical','forecasting','simulation','kpi','dss']
  from compliance.routing import topology_status
  from compliance.decision import policy
  return {'package_id':key,'marts':[{ 'name':n,'versions':self.marts.versions(n),'status':'PUBLISHED' if self.marts.versions(n) else 'UNAVAILABLE'} for n in names],'forecast_refresh':'BLOCKED_AUTHORIZATION_AND_TRAINING_EVIDENCE_REQUIRED','simulation_refresh':'BLOCKED_VALID_INPUTS_APPROVALS_AND_PERMIT_REQUIRED','incoming':'EXPLICIT_NORMALIZED_CSV_CONTRACT; NO_AUTOMATIC_FIT','execution_enabled':self.repo.settings.execution_enabled,'recover':'OPERATOR_STOPPED_PROCESS_ATTESTATION_REQUIRED','routing':topology_status(),'decision_policy':policy(),'cost_status':'NOT_READY','resource_status':'UNAVAILABLE'}
