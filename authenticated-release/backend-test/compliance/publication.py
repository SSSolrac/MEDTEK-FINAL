"""Output-specific publication of already validated run evidence; never legacy fallback."""
from services.staging_result_repository import StagingResultRepository
from services.staging_dss_service import StagingDSSService,kpi_contract

def publish_result(repo,marts,result_id,stage,stages):
 rr=StagingResultRepository(repo);r=rr.get(result_id)
 lineage={'source_hashes':[result_id],'package_id':r['package_id'],'workload_id':r['workload_id'],'candidate_id':stages['workload']['candidate_id'],'result_id':result_id,'metric_version':r['metric_definition_version']}
 if stage=='kpi_mart':
  rows=[dict(k,network=n['network']) for n in r['networks'] for k in kpi_contract(n['kpis'])]
  # Publish the approved workload as a new simulation-mart version; the pending candidate stays immutable.
  from services.scenario_package import frame
  w=repo.get('workload',r['workload_id']);ledger=frame(repo.artifact(w['ledger_artifact']).read_bytes())
  simrows=[{'product_id':x['Product_ID'],'week':x['Forecast_Week'],'region':x['Region'],'quantity':x['Regional_Forecast_Qty'],'disposition':x.get('Disposition'),'simulation_eligible':bool(x['Simulation_Eligible_Flag'])} for x in ledger.to_dict('records')]
  simver=marts.publish('simulation',simrows,lineage=lineage,dependencies={'forecasting':stages['workload'].get('forecast_publication',stages['forecast_mart']['publication'])})['version']
  version=marts.publish('kpi',rows,lineage=lineage,dependencies={'simulation':simver})['version']
 else:
  svc=StagingDSSService(rr);decision=svc.recommendation(result_id);rows=[{'network':n['network'],'recommendation':decision,'evaluation':svc.evaluation(result_id)} for n in r['networks']]
  version=marts.publish('dss',rows,lineage=lineage,dependencies={'kpi':stages['kpi_mart']['publication']})['version']
 return {'status':'COMPLETED','publication':version}
