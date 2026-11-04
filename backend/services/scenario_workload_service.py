import pandas as pd
from services.scenario_package import frame
from services.saved_forecast_service import SavedForecastService
from analytics.data_preparation.simulation_input_builder import assess_saved_forecast
from services.scenario_preflight import preflight
from services.scenario_repository import identity,canonical

class ScenarioWorkloadService:
    def __init__(self,repo):self.repo=repo;self.forecasts=SavedForecastService(repo)
    def assess(self,package_id):
        p=self.forecasts.package(package_id);f=self.forecasts.data(package_id)
        refs={role:frame(self.repo.artifact(key).read_bytes()) for role,key in p['references'].items() if role!='source_handoff'}
        products,ledger,residual=assess_saved_forecast(forecast=f,references=refs)
        artifact=self.repo.blob(ledger.to_csv(index=False).encode())
        product_artifact=self.repo.blob(canonical(products).encode())
        demand=ledger.rename(columns={'Region_Scope':'Region_Scope'})
        pf=preflight(demand,refs)
        quantities={status:float(ledger.loc[ledger.Disposition.eq(status),'Regional_Forecast_Qty'].sum()) for status in ['ADMITTED','EXCLUDED','HOLD']}
        body={'package_id':package_id,'reference_bundle_id':p['reference_bundle_id'],'status':'BLOCKED','approval_status':'PENDING',
              'ledger_artifact':artifact,'products_artifact':product_artifact,'source_products':len(products),'source_weekly_records':len(f),
              'source_quantity':float(f.Forecast_Qty.sum()),'conditional_accounting_quantities':quantities,'max_weekly_residual':residual,
              'admitted_quantity':None,'admitted_products':None,'coverage_status':'ASSESSED_PENDING_SCOPE_APPROVAL',
              'basis':'STATIC_CONDITIONAL_EXISTING_REFERENCES; NO_RUNNABLE_WORKLOAD_CREATED','preflight':pf}
        key=self.repo.put('assessment',body)
        return dict(body,assessment_id=key)
    def coverage(self,package_id,assessment_id=None,offset=0,limit=100):
        self.forecasts.package(package_id)
        if not assessment_id:
            return {'package_id':package_id,'coverage_status':'NOT_BUILT','admitted_quantity':None,'admitted_products':None,'excluded_quantity':None,'held_quantity':None,'records':[]}
        from services.staging_settings import StagingError
        a=self.repo.get('assessment',assessment_id)
        if a['package_id']!=package_id:raise StagingError('LINEAGE_MISMATCH','Assessment belongs to another forecast package.',409)
        import json
        products=json.loads(self.repo.artifact(a['products_artifact']).read_text())
        return dict(a,assessment_id=assessment_id,count=len(products),offset=offset,limit=limit,records=products[offset:offset+limit])

    def prepare_candidate(self,package_id,policy_id,assessment_id=None):
        """D14: materialize conditional exposure, without admitting a workload."""
        import json
        from services.scenario_policy_contract import ScenarioPolicyContract
        from services.scenario_readiness import validate_ledger,blocked_evidence
        from services.staging_settings import StagingError
        policy=ScenarioPolicyContract(self.repo).get(policy_id)
        if policy['package_id']!=package_id:raise StagingError('LINEAGE_MISMATCH','Policy belongs to another scenario.',409)
        a=self.repo.get('assessment',assessment_id) if assessment_id else self.assess(package_id)
        if a['package_id']!=package_id or a['reference_bundle_id']!=policy['reference_bundle_id']:
            raise StagingError('LINEAGE_MISMATCH','Assessment/reference package mismatch.',409)
        if not assessment_id:assessment_id=a['assessment_id']
        products=json.loads(self.repo.artifact(a['products_artifact']).read_text());info={p['Product_ID']:p for p in products}
        ledger=frame(self.repo.artifact(a['ledger_artifact']).read_bytes())
        f=self.forecasts.data(package_id);validate_ledger(f,ledger)
        choices=[];flow_codes=set()
        for row in ledger.to_dict('records'):
            p=info[row['Product_ID']]
            edges=[edge for edge in p['hub_states'] if edge['region']==row['Region']]
            both=all(any(e['network']==network and e['ready'] for e in edges) for network in ['CENTRALIZED','DECENTRALIZED'])
            source_ready=p['physical_mapping_ready'] and not p['flow_blockers'] and both
            if row['Region_Scope']!='GEOGRAPHIC' or p['existing_nonphysical_exclusion']:
                choice='EXISTING_SCOPE_EXCLUSION_PENDING_CONFIRMATION'
            elif source_ready:choice='PHYSICAL_CANDIDATE_PENDING_APPROVAL'
            else:
                choice='HOLD_SOURCE_CLARIFICATION'
                flow_codes.update(p['flow_blockers'] or ['EFFECTIVE_HUB_STATE_NOT_READY'])
            choices.append(choice)
        ledger['Candidate_Disposition']=choices
        ledger['Candidate_Eligible_Flag']=ledger.Candidate_Disposition.eq('PHYSICAL_CANDIDATE_PENDING_APPROVAL') & ledger.Regional_Forecast_Qty.gt(1e-9)
        # Existing Simulation_Eligible_Flag remains false; this is not runnable demand.
        scope_records=ledger[['Product_ID','Region','Region_Scope','Candidate_Disposition']].drop_duplicates().sort_values(['Product_ID','Region']).to_dict('records')
        scope={'schema_version':1,'scope_records':scope_records,'reference_bundle_id':policy['reference_bundle_id'],'policy_version':policy['policy_version'],
               'status':'PENDING_APPROVAL','no_automatic_alias_or_unit_conversion':True,'no_geographic_renormalization':True}
        scope_id=identity(scope)
        artifact=self.repo.blob(ledger.to_csv(index=False).encode());scope_artifact=self.repo.blob(canonical(scope).encode())
        quantities={name:float(ledger.loc[ledger.Candidate_Disposition.eq(name),'Regional_Forecast_Qty'].sum()) for name in sorted(set(choices))}
        body={'schema_version':2,'package_id':package_id,'policy_id':policy_id,'policy_version':policy['policy_version'],'assessment_id':assessment_id,
              'reference_bundle_id':policy['reference_bundle_id'],'references':policy['references'],'scope_id':scope_id,'scope_artifact':scope_artifact,
              'ledger_artifact':artifact,'products_artifact':a['products_artifact'],'status':'PENDING_APPROVAL','activation_status':'BLOCKED',
              'source_products':f.Product_ID.nunique(),'source_weekly_records':len(f),'source_quantity':float(f.Forecast_Qty.sum()),
              'conditional_quantities':quantities,'candidate_physical_quantity':float(ledger.loc[ledger.Candidate_Eligible_Flag,'Regional_Forecast_Qty'].sum()),
              'admitted_quantity':None,'flow_gate_codes':sorted(flow_codes),'evidence_limitations':blocked_evidence(self.repo.get('package',package_id))}
        # pandas scalar counters must become ordinary JSON integers.
        body['source_products']=int(body['source_products'])
        key=self.repo.put('candidate',body)
        return dict(body,candidate_id=key)

    def candidate(self,candidate_id):
        from services.staging_settings import StagingError
        from services.scenario_policy_contract import ScenarioPolicyContract
        from services.scenario_readiness import validate_ledger
        c=self.repo.get('candidate',candidate_id);p=self.forecasts.package(c['package_id']);policy=ScenarioPolicyContract(self.repo).get(c['policy_id'])
        if c['reference_bundle_id']!=p['reference_bundle_id'] or policy['package_id']!=c['package_id'] or c['references']!=policy['references']:
            raise StagingError('LINEAGE_MISMATCH','Candidate identity mismatch.',409)
        for role in ['ledger_artifact','products_artifact','scope_artifact']:self.repo.artifact(c[role])
        validate_ledger(self.forecasts.data(c['package_id']),frame(self.repo.artifact(c['ledger_artifact']).read_bytes()))
        return dict(c,candidate_id=candidate_id)
