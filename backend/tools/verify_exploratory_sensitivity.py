"""Financial/score sensitivity using the installed calculator and disposable inputs.

No simulation, acceptance, application inputs or interface changes. All parameter
ranges are analyst-selected exploratory stress tests, not empirical intervals.
"""
import argparse
import copy
import csv
import json
import io
from zipfile import ZipFile, BadZipFile
import math
import shutil
import sys
import tempfile
from pathlib import Path

BACKEND=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BACKEND))
from services import exploratory_tlc as tlc
from tools.exploratory_inputs import proposal_directory, require_file
C,D=tlc.SCENARIOS
OUTPUT=BACKEND/'audit_evidence/final_sensitivity_verification'

def dump(path,value):path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def csvout(path,rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def margin(result):return result['exploratory_scoring']['score_delta_D_minus_C']

class Experiment:
    def __init__(self,source,scratch,archive=None,delivery_evidence=None):
        self.source=proposal_directory(source);self.scratch=Path(scratch)
        require_file(self.source/"manifest.json", "Proposal manifest")
        for name in ['proposed_inputs/component_costs.csv', 'proposed_inputs/holding_assumption.json',
                     'proposed_inputs/resource_assumptions.csv', 'proposed_inputs/normalization_proposal.json',
                     'proposed_inputs/missing_valuation_overrides.csv', 'PROPOSAL_ASSUMPTIONS.json',
                     'sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv', 'frozen/paired_summary.json',
                     'frozen/paired_result.json', 'frozen/valuation_exposure_readiness.csv']:
            require_file(self.source/name, 'Sensitivity revision input '+name)
        self.rows=tlc.rows_csv(self.source/'proposed_inputs/component_costs.csv')
        self.holding=tlc.load_json(self.source/'proposed_inputs/holding_assumption.json')
        self.resources=tlc.rows_csv(self.source/'proposed_inputs/resource_assumptions.csv')
        self.norm=tlc.load_json(self.source/'proposed_inputs/normalization_proposal.json')
        self.manifest=tlc.load_json(self.source/'manifest.json')
        self.proposal=tlc.load_json(self.source/'PROPOSAL_ASSUMPTIONS.json')
        config=self.manifest.get('sensitivity_inputs', {})
        archive=archive or config.get('archive')
        if not archive:
            raise ValueError('Sensitivity archive is not configured. Pass --archive or reinstall with --sensitivity-evidence to record its reference.')
        archive=require_file(archive, 'Sensitivity proposal archive (--archive)')
        if tlc.sha(archive)!=self.manifest['source_package_sha256']:
            raise ValueError('Sensitivity archive fingerprint differs from the installed proposal; supply its original archive')
        with ZipFile(archive) as z:
            def member(name):
                try:return z.read('MedTek_Proposed_Complete_TLC/'+name).decode('utf-8-sig')
                except KeyError:raise ValueError('Proposal archive lacks sensitivity input '+name+'; obtain the complete authorized archive') from None
            preview=json.loads(member('PROPOSED_OFFLINE_TLC_PREVIEW.json'))
            self.original_table=list(csv.DictReader(io.StringIO(member('PROPOSED_COST_SENSITIVITY.csv'))))
        self.ship=preview['projected_shipments'] # Proposed units/rates only; never preview TLC/scores.
        self.base=tlc.calculate_exploratory(self.source)
        self.units=self.base['physical']['demand_units']
        stage=delivery_evidence or config.get('delivery_evidence_dir')
        if not stage:
            raise ValueError('Delivery evidence is not configured. Pass --delivery-evidence containing both scenario_event_reconciliation.json files, or reinstall with --sensitivity-evidence.')
        stage=Path(stage).expanduser().resolve()
        self.events={}
        for scenario in tlc.SCENARIOS:
            name=scenario+'_event_reconciliation.json'
            path=require_file(stage/name, 'Delivery event reconciliation (--delivery-evidence)')
            expected=config.get('delivery_sha256', {}).get(name)
            if expected and tlc.sha(path)!=expected:
                raise ValueError('Delivery evidence fingerprint changed: '+name)
            count=tlc.load_json(path).get('Event_Count')
            if isinstance(count,bool) or not isinstance(count,int) or count<=0:
                raise ValueError('Delivery reconciliation requires a positive integer Event_Count: '+name)
            self.events[scenario]=count
        # Keep immutable evidence external; only editable assumptions are copied.
        self.scratch.mkdir()
        shutil.copytree(self.source/'proposed_inputs', self.scratch/'proposed_inputs')
        (self.scratch/'frozen').symlink_to((self.source/'frozen').resolve(), target_is_directory=True)
        (self.scratch/'sources').symlink_to((self.source/'sources').resolve(), target_is_directory=True)
        self.calls=0
        for s in tlc.SCENARIOS:
            for component,prefix in [('SUPPLIER_INBOUND','inbound'),('CUSTOMER_DELIVERY','delivery')]:
                estimate=self.ship[s][prefix+'_shipments']*self.ship[s][prefix+'_rate']
                assert math.isclose(estimate,self.base['costs'][s]['components'][component],abs_tol=1e-5,rel_tol=0)
            assert math.ceil(self.events[s]/self.proposal['delivery_events_per_estimated_shipment'][s])==self.ship[s]['delivery_shipments']

    def run(self,params):
        rows=copy.deepcopy(self.rows);holding=copy.deepcopy(self.holding)
        resources=copy.deepcopy(self.resources);norm=copy.deepcopy(self.norm)
        by={(r['Scenario'],r['Component']):r for r in rows}
        trace={'parameters':params,'estimated_billable_shipments':{},'linked_other_cost_rule':'When facility/labour changes, OTHER_LOGISTICS follows original proposed 2% rule; no other cost or resource linkage inferred.'}
        def change(s,c,value):
            r=by[s,c];r['Amount_PHP']=str(value)
            r['Estimation_Method']+=' | EXPLORATORY SENSITIVITY '+json.dumps(params,sort_keys=True)
        for s,prefix in [(C,'C'),(D,'D')]:
            ship=self.ship[s];inbound=ship['inbound_shipments']
            if prefix+'_inbound_shipments' in params:inbound=int(params[prefix+'_inbound_shipments'])
            rate_factor=params.get('common_inbound_rate_factor',1)*params.get(prefix+'_inbound_rate_factor',1)
            if rate_factor!=1 or inbound!=ship['inbound_shipments']:
                change(s,'SUPPLIER_INBOUND',round(inbound*ship['inbound_rate']*rate_factor,6))
            consolidation=params.get(prefix+'_events_per_shipment',self.proposal['delivery_events_per_estimated_shipment'][s])
            count=math.ceil(self.events[s]/consolidation)
            if prefix+'_events_per_shipment' in params:
                change(s,'CUSTOMER_DELIVERY',round(count*ship['delivery_rate'],6))
            trace['estimated_billable_shipments'][s]={'inbound':inbound,'delivery':count,'delivery_events_per_shipment':consolidation,'status':'UNAPPROVED_COUNT_PROXY_NOT_ACTUAL_SHIPMENTS'}
            operating_changed=False
            for component,label in [('FACILITY_WAREHOUSE','facility'),('LOGISTICS_LABOUR','labour')]:
                factor=params.get(prefix+'_'+label+'_factor',1)
                if factor!=1:
                    change(s,component,round(float(by[s,component]['Amount_PHP'])*factor,6));operating_changed=True
            if operating_changed:
                change(s,'OTHER_LOGISTICS',round((float(by[s,'FACILITY_WAREHOUSE']['Amount_PHP'])+float(by[s,'LOGISTICS_LABOUR']['Amount_PHP']))*self.proposal['other_nontransport_pct_of_facility_plus_labour'],6))
            for r in resources:
                if r['Scenario']!=s:continue
                if prefix+'_available_factor' in params:r['Available_Hours']=str(float(r['Available_Hours'])*params[prefix+'_available_factor'])
                if prefix+'_util_pct' in params:r['Busy_Hours']=str(float(r['Available_Hours'])*params[prefix+'_util_pct']/100)
                if prefix+'_available_factor' in params or prefix+'_util_pct' in params:
                    r['Capacity_Assumption']+=' | EXPLORATORY sensitivity; payroll/service held fixed; not a measured schedule: '+json.dumps(params,sort_keys=True)
        if 'holding_rate' in params:
            holding['annual_rate']=params['holding_rate'];holding['reference']+=' | EXPLORATORY rate sensitivity'
        for key,code,field in [('tlc_upper_per_unit','TOTAL_LOGISTICS_COST','upper_bound'),('lead_upper_days','LEAD_TIME','upper_bound'),
                               ('resource_target_lower','RESOURCE_UTILIZATION','target_lower'),('resource_target_upper','RESOURCE_UTILIZATION','target_upper')]:
            if key in params:
                norm['rules'][code][field]=params[key]*self.units if key=='tlc_upper_per_unit' else params[key]
                norm['rules'][code]['reference_basis']+=' | EXPLORATORY common-reference sensitivity; not approved or optimized scale'
        paths=self.scratch/'proposed_inputs'
        csvout(paths/'component_costs.csv',rows);csvout(paths/'resource_assumptions.csv',resources)
        dump(paths/'holding_assumption.json',holding);dump(paths/'normalization_proposal.json',norm)
        manifest=dict(self.manifest,version='SENSITIVITY_UNAPPROVED_'+json.dumps(params,sort_keys=True))
        dump(self.scratch/'manifest.json',manifest)
        result=tlc.calculate_exploratory(self.scratch);self.calls+=1
        assert result['calculation_readiness']=='COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED'
        assert not result['missing_inputs'] and result['approval']=='NONE_RECORDED'
        for status in ['strict_operational_TLC_status','accepted_conditional_TLC_status','accepted_conditional_recommendation']:assert result[status]=='NOT_READY'
        assert result['actual_cached_service_kpis']==self.base['actual_cached_service_kpis']
        for s in tlc.SCENARIOS:
            assert result['costs'][s]['total_php']==math.fsum(result['costs'][s]['components'].values())
            items=result['exploratory_scoring']['breakdown'][s]
            assert {k:v['weight'] for k,v in items.items()}==tlc.WEIGHTS
            assert sum(v['weight'] for v in items.values())==100
            assert result['exploratory_scoring']['scores'][s]==math.fsum(v['weighted_contribution'] for v in items.values())
        return result,trace

def bisect_break_even(exp,name,params,low,high,direction,kind='SINGLE_VARIABLE'):
    history=[]
    def f(x):
        result,_=exp.run(params(x));y=margin(result)
        history.append(dict(value=x,margin_D_minus_C=y,input_revision=result['input_revision_sha256']))
        return y
    a,b=low,high;fa,fb=f(a),f(b)
    assert fa*fb<0,(name,fa,fb)
    for _ in range(44):
        mid=(a+b)/2;fm=f(mid)
        if fm==0:a=b=mid;break
        if fa*fm>0:a,fa=mid,fm
        else:b,fb=mid,fm
    root=(a+b)/2
    # Both sides use the actual calculator; don't infer a preference from rounding.
    step=max(1e-6,abs(root)*1e-5)
    left,_=exp.run(params(root-step));right,_=exp.run(params(root+step))
    assert margin(left)*margin(right)<0,name
    return dict(Driver=name,Kind=kind,Break_Even_Value=root,D_Preferred_When=direction,
        Below_Value=root-step,Below_Margin_D_minus_C=margin(left),Above_Value=root+step,
        Above_Margin_D_minus_C=margin(right),Baseline_Other_Assumptions_Held=True,
        Trace=history)

def main(source=None,output=OUTPUT,archive=None,delivery_evidence=None):
    source=proposal_directory(source)
    output.mkdir(parents=True,exist_ok=True);results=[];details={};breaks=[]
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        exp=Experiment(source,Path(tmp)/'proposal',archive,delivery_evidence);base=exp.base
        def save(name,kind,params,note):
            r,t=exp.run(params)
            row=dict(Case=name,Kind=kind,Parameters_JSON=json.dumps(params,sort_keys=True),Rationale=note,
                C_TLC_PHP=r['costs'][C]['total_php'],D_TLC_PHP=r['costs'][D]['total_php'],
                C_Score=r['exploratory_scoring']['scores'][C],D_Score=r['exploratory_scoring']['scores'][D],
                C_Score_Change=r['exploratory_scoring']['scores'][C]-base['exploratory_scoring']['scores'][C],
                D_Score_Change=r['exploratory_scoring']['scores'][D]-base['exploratory_scoring']['scores'][D],
                Margin_D_minus_C=margin(r),Margin_Change=margin(r)-margin(base),Preference=r['exploratory_scoring']['preference'],
                C_Util_Pct=r['resource_assumptions'][C]['value_percent'],D_Util_Pct=r['resource_assumptions'][D]['value_percent'],
                Assumption_Status=r['assumption_status'],Accepted_Recommendation=r['accepted_conditional_recommendation'],
                Input_SHA256=r['input_revision_sha256'])
            results.append(row);details[name]={'input_transformation':t,'calculated_result':r};return row
        save('BASELINE','BASELINE',{},'Unchanged installed proposal; numerical results are calculated, not supplied as output constants')
        grids={
            'D_inbound_rate_factor':[.8,.9,1.1,1.2], 'C_inbound_rate_factor':[.8,.9,1.1,1.2],
            'common_inbound_rate_factor':[.8,.9,1.1,1.2],
            'D_inbound_shipments':[480,560,600,604,720,800],
            'D_events_per_shipment':[20,22.5,27.5,30,35,39,40,45],
            'C_events_per_shipment':[15,18,22,25], 'holding_rate':[.1,.15,.25,.3],
            'D_facility_factor':[.8,.9,1.1,1.2], 'D_labour_factor':[.8,.9,1.1,1.2],
            'C_facility_factor':[.8,1.2], 'C_labour_factor':[.8,1.2],
            'D_util_pct':[45,50,55,60,70,75,85,90,95], 'C_available_factor':[.9,1.1,1.2],
            'tlc_upper_per_unit':[750,900,1100,1250], 'lead_upper_days':[45,60,75,105,120],
            'resource_target_lower':[60,65,70,80], 'resource_target_upper':[80,90]}
        for driver,values in grids.items():
            for value in values:
                save(f'{driver}={value}','SINGLE_VARIABLE',{driver:value},
                     'Analyst-selected exploratory variation, not an empirical bound. Derived OTHER follows facility/labour; shipment counts use ceil. All other primitive controls fixed.')
        old=exp.original_table;old_audit=[]
        for i,row in enumerate(old,1):
            rate=float(row['Holding_Rate']);count=int(float(row['Estimated_D_Inbound_Shipments']))
            p={}
            if rate!=exp.holding['annual_rate']:p['holding_rate']=rate
            if count!=exp.ship[D]['inbound_shipments']:p['D_inbound_shipments']=count
            kind='BASELINE' if not p else 'SINGLE_VARIABLE' if len(p)==1 else 'COMBINED'
            r=save(f'EXISTING_TABLE_{i}',kind,p,'Reuses existing cost-only grid; classification counts changed baseline controls; now computes all seven KPIs.')
            assert abs(r['C_TLC_PHP']-float(row['Centralized_Proposed_TLC_PHP']))<.011
            assert abs(r['D_TLC_PHP']-float(row['Decentralized_Proposed_TLC_PHP']))<.011
            old_audit.append(dict(Source_Row=i+1,Correct_Classification=kind,Original_Caveat=row['Caveat'],C_Cost_Reconciled=True,D_Cost_Reconciled=True,Calculated_Seven_KPI_Preference=r['Preference']))
        for name,p in [
            ('D_FAVOURABLE_MODEST',{'D_inbound_rate_factor':.9,'holding_rate':.15,'D_facility_factor':.9,'D_labour_factor':.9,'D_util_pct':60}),
            ('D_ADVERSE_MODEST',{'D_inbound_rate_factor':1.1,'holding_rate':.25,'D_facility_factor':1.1,'D_labour_factor':1.1,'D_util_pct':45}),
            ('SHARED_REFERENCE_CHANGE',{'common_inbound_rate_factor':.9,'holding_rate':.15,'tlc_upper_per_unit':1100,'lead_upper_days':75}),
            ('D_CAPACITY_PAYROLL_REDUCTION',{'D_available_factor':.8,'D_labour_factor':.8}),
            ('D_OPERATING_BUDGET_REDUCTION',{'D_facility_factor':.8,'D_labour_factor':.8})]:
            save(name,'COMBINED',p,'Joint hypothetical assumptions; not attributable to any one variable, not a forecast or a validated staffing plan.')
        specifications=[
            ('D_inbound_rate_factor',.8,1,'below'),('C_inbound_rate_factor',1,1.5,'above'),
            ('common_inbound_rate_factor',.8,1,'below'),('holding_rate',.001,.2,'below'),
            ('D_facility_factor',.001,1,'below'),('D_labour_factor',.001,1,'below'),
            ('D_util_pct',50,75,'above this lower crossing, until upper crossing'),
            ('D_util_pct_upper_crossing',85,100,'below this upper crossing, above lower crossing'),
            ('C_available_factor',1,1.2,'above within tested range'),
            ('tlc_upper_per_unit',1000,1250,'above'),('lead_upper_days',45,90,'below')]
        for name,a,b,direction in specifications:
            key='D_util_pct' if name=='D_util_pct_upper_crossing' else name
            breaks.append(bisect_break_even(exp,name,lambda x,k=key:{k:x},a,b,direction))
        breaks.append(bisect_break_even(exp,'D_joint_facility_labour_factor',lambda x:{'D_facility_factor':x,'D_labour_factor':x},.001,1,'below','COMBINED_COUPLED_BUDGET'))
        for row in breaks:
            row['Threshold_Scope']=('EXTRAPOLATED_BEYOND_PRIMARY_GRID_NOT_A_FEASIBILITY_CLAIM' if row['Driver'] in
                {'holding_rate','C_inbound_rate_factor','D_facility_factor','D_labour_factor','D_joint_facility_labour_factor'}
                else 'WITHIN_EXPLORATORY_GRID_NOT_EMPIRICALLY_VALIDATED')
        # Discrete consolidation cannot be solved as a smooth cost line.
        discrete=[]
        for key,values in [('D_inbound_shipments',range(590,641)),('D_events_per_shipment',range(25,46)),('C_events_per_shipment',range(10,21))]:
            trial=[]
            for value in values:
                r,t=exp.run({key:value});trial.append(dict(value=value,margin=margin(r),preference=r['exploratory_scoring']['preference'],units=t['estimated_billable_shipments']))
            switches=[{'left':a,'right':b} for a,b in zip(trial,trial[1:]) if (a['margin']>0)!=(b['margin']>0)]
            assert len(switches)==1,key
            discrete.append(dict(Driver=key,Type='DISCRETE_PREFERENCE_SWITCH_NOT_EXACT_TIE',Transitions=switches,Trace=trial))
        # A fractional average consolidation ratio is also admissible in the
        # supplied ceil model. Verify the adjacent billable-count boundary.
        saving=-margin(base)*exp.norm['rules']['TOTAL_LOGISTICS_COST']['upper_bound']/tlc.WEIGHTS['TOTAL_LOGISTICS_COST']
        max_count=math.floor(exp.ship[D]['delivery_shipments']-saving/exp.ship[D]['delivery_rate'])
        ratio=exp.events[D]/max_count
        adjacent=[]
        for value in [ratio*(1-1e-10),ratio*(1+1e-10)]:
            r,t=exp.run({'D_events_per_shipment':value})
            adjacent.append(dict(value=value,margin=margin(r),preference=r['exploratory_scoring']['preference'],units=t['estimated_billable_shipments']))
        assert adjacent[0]['margin']<0<adjacent[1]['margin']
        discrete.append(dict(Driver='D_average_events_per_shipment',Type='CEILING_DISCONTINUITY_NOT_EXACT_TIE',
            Boundary_Ratio=ratio,Maximum_D_Billable_Delivery_Count_For_Preference=max_count,
            Transitions=[dict(left=adjacent[0],right=adjacent[1])],Trace=adjacent))
        # Same +/-10% relative stress for comparability; not a probability/importance claim.
        ranking=[]
        bases={'D_inbound_rate_factor':1,'C_inbound_rate_factor':1,'common_inbound_rate_factor':1,
               'D_events_per_shipment':25,'C_events_per_shipment':20,'holding_rate':.2,
               'D_facility_factor':1,'D_labour_factor':1,'D_util_pct':base['resource_assumptions'][D]['value_percent'],
               'C_available_factor':1,'tlc_upper_per_unit':1000,'lead_upper_days':90,'resource_target_lower':75}
        for key,value in bases.items():
            lo=save(f'RANK_{key}_MINUS10','SINGLE_VARIABLE',{key:value*.9},'Standardized -10% relative exploratory stress; no empirical likelihood assigned')
            hi=save(f'RANK_{key}_PLUS10','SINGLE_VARIABLE',{key:value*1.1},'Standardized +10% relative exploratory stress; no empirical likelihood assigned')
            ranking.append(dict(Driver=key,Minus10_Margin_D_minus_C=lo['Margin_D_minus_C'],Plus10_Margin_D_minus_C=hi['Margin_D_minus_C'],
                Largest_Absolute_Margin_Change=max(abs(lo['Margin_Change']),abs(hi['Margin_Change']))))
        ranking.sort(key=lambda r:r['Largest_Absolute_Margin_Change'],reverse=True)
        dump(output/'case_details.json',details);csvout(output/'scenario_results.csv',results)
        dump(output/'break_even_verification.json',breaks);dump(output/'discrete_switches.json',discrete)
        csvout(output/'driver_ranking.csv',ranking);csvout(output/'existing_sensitivity_reconciliation.csv',old_audit)
        summary=dict(Status='EXPLORATORY_UNAPPROVED_SENSITIVITY_VERIFIED',Calculator_Calls=exp.calls,Saved_Cases=len(results),
            Case_Types={k:sum(r['Kind']==k for r in results) for k in ['BASELINE','SINGLE_VARIABLE','COMBINED']},
            Baseline=results[0],Continuous_Crossings=len(breaks),Discrete_Switches=len(discrete),
            Existing_Table_Rows_Reconciled=len(old_audit),Fixed_Weights=tlc.WEIGHTS,
            D_Only_Cost_Saving_PHP_At_Score_Tie=saving,
            OTIF_Stockout_Interpretation=base['kpi_relationship'],Simulation_Rerun=False,
            Accepted_Recommendation='NOT_READY',Range_Status='ANALYST_SELECTED_EXPLORATORY_NOT_EMPIRICAL',
            Calculator_SHA256=tlc.sha(tlc.__file__),Verification_Script_SHA256=tlc.sha(__file__))
        dump(output/'summary.json',summary)
        print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,help='Installed revision; defaults to MEDTEK_EXPLORATORY_INPUT_DIR')
    p.add_argument('--output',type=Path,default=OUTPUT)
    p.add_argument('--archive',type=Path,help='Authorized original proposal archive; overrides its private manifest reference')
    p.add_argument('--delivery-evidence',type=Path,help='Directory of two scenario event reconciliation JSON files')
    a=p.parse_args()
    try:main(a.source,a.output,a.archive,a.delivery_evidence)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        p.exit(2, 'Sensitivity verification failed: '+str(error)+'\n')
