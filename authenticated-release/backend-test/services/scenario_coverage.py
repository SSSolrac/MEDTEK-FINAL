"""Static joins only. Unknown mappings remain held; no source correction."""
import json
import pandas as pd
import numpy as np
from services.saved_forecast_service import GEOGRAPHIC,records
from services.staging_settings import StagingError

def flag(v):
    if pd.isna(v):return None
    s=str(v).strip().upper()
    if s in {'TRUE','1','1.0','YES','READY'}:return True
    if s in {'FALSE','0','0.0','NO'}:return False
    return None

def assess_products(f,refs):
    master=refs.get('master',pd.DataFrame(columns=['Product_ID','UOM']))
    evidence=refs.get('base_uom_evidence',pd.DataFrame(columns=['Product_ID']))
    policy=refs.get('policy',pd.DataFrame(columns=['Product_ID','Scenario','Hub_ID']))
    hubs=refs.get('hub_map',pd.DataFrame(columns=['Scenario','Region','Primary_Hub']))
    weights=refs.get('shipping_weights',pd.DataFrame(columns=['Product_ID']))
    result=[]
    for product,g in f.groupby('Product_ID',sort=True):
        m=master[master.Product_ID.eq(product)];e=evidence[evidence.Product_ID.eq(product)];p=policy[policy.Product_ID.eq(product)]
        reasons=[];cost=[]
        uoms=[]
        if len(e)==1:
            try:uoms=json.loads(e.iloc[0].get('Selected_2025_Base_UOMs','[]'))
            except (TypeError,ValueError):reasons.append('BASE_UOM_EVIDENCE_INVALID')
        exact=m[m.UOM.isin(uoms)]
        if m.empty:reasons.append('MASTER_MISSING')
        if len(uoms)!=1 or len(exact)!=1:reasons.append('BASE_UOM_MAPPING_NOT_UNIQUE')
        physical={flag(x) for x in m.get('Physical_Product_Flag',[])}
        eligible={flag(x) for x in m.get('Simulation_Eligible_Flag',[])}
        if len(physical)>1 or len(eligible)>1:reasons.append('ID_PHYSICAL_FLAG_CONFLICT')
        nonphysical=not m.empty and physical=={False} and eligible=={False}
        physical_ok=len(exact)==1 and flag(exact.iloc[0].get('Physical_Product_Flag')) is True and flag(exact.iloc[0].get('Simulation_Eligible_Flag')) is True and 'ID_PHYSICAL_FLAG_CONFLICT' not in reasons
        if not physical_ok and not nonphysical:reasons.append('PHYSICAL_ELIGIBILITY_UNRESOLVED')
        if len(exact)==1:
            uc=pd.to_numeric(pd.Series([exact.iloc[0].get('Unit_Cost')]),errors='coerce').iloc[0]
            cost_ready=bool(pd.notna(uc) and np.isfinite(uc) and uc>0 and flag(exact.iloc[0].get('Cost_Ready_Flag')) is True)
        else:uc=None;cost_ready=False
        if not cost_ready:cost.append('UNIT_COST_UNAVAILABLE_OR_AMBIGUOUS')
        if weights.empty or weights[weights.Product_ID.eq(product)].empty:cost.append('SHIPPING_WEIGHT_REFERENCE_MISSING')
        state_edges=[]
        for network in ['CENTRALIZED','DECENTRALIZED']:
            central=p[p.Scenario.eq(network)&p.Hub_ID.eq('MANILA')]
            central_ready=len(central)==1 and flag(central.iloc[0].get('Policy_Ready_Flag')) is True and flag(central.iloc[0].get('Required_Policy_Flag')) is True
            if physical_ok and not central_ready:reasons.append(network+'_MANILA_POLICY_MISSING_OR_NOT_READY')
            for row in hubs[hubs.Scenario.eq(network)].to_dict('records'):
                if flag(row.get('Active_Flag')) is not True:continue
                hub=row['Primary_Hub'];sat=p[p.Scenario.eq(network)&p.Hub_ID.eq(hub)]
                ready=len(sat)==1 and flag(sat.iloc[0].get('Policy_Ready_Flag')) is True and flag(sat.iloc[0].get('Required_Policy_Flag')) is True
                effective=hub if ready else 'MANILA'
                state_edges.append({'network':network,'region':row['Region'],'primary_hub':hub,'effective_hub':effective,'ready':ready if hub==effective else central_ready})
        result.append({'Product_ID':product,'forecast_quantity':float(g.Forecast_Qty.sum()),'base_uoms':uoms,'master_rows':len(m),'exact_base_uom_rows':len(exact),
                       'existing_nonphysical_exclusion':nonphysical,'physical_mapping_ready':physical_ok,'flow_blockers':sorted(set(reasons)),
                       'cost_blockers':cost,'unit_cost':float(uc) if cost_ready else None,'unit_cost_ready':cost_ready,
                       'hub_states':state_edges,'approval_status':'PENDING','source_identity_resolution':'NO_ALIAS_APPLIED'})
    return result

def allocation_ledger(f,shares,products):
    """Shares are conditional reference exposure, never an approved workload."""
    lookup={p['Product_ID']:p for p in products};rows=[]
    for product,g in f.groupby('Product_ID',sort=True):
        sh=shares[shares.Product_ID.eq(product)] if 'Product_ID' in shares else pd.DataFrame()
        buckets=[]
        for r in sh.to_dict('records'):
            value=r.get('Observed_Regional_Share')
            try:value=float(value)
            except (ValueError,TypeError):raise StagingError('REGION_SHARE_INVALID','Existing share must be finite and nonnegative.')
            if not np.isfinite(value) or not 0<=value<=1:raise StagingError('REGION_SHARE_INVALID','Existing share must be finite and nonnegative.')
            region=r.get('Customer_Region');region='UNKNOWN_REGION' if pd.isna(region) or not str(region).strip() else str(region).strip().upper()
            buckets.append((region,value))
        if len({r for r,_ in buckets})!=len(buckets):raise StagingError('DUPLICATE_REGION','Duplicate product-region reference.')
        total=sum(v for _,v in buckets)
        if total>1+1e-12:raise StagingError('REGION_SHARE_INVALID','Existing shares exceed one; no renormalization permitted.')
        residual=max(0.,1-total)
        if residual:
            if any(r=='UNKNOWN_REGION' for r,_ in buckets):
                # Do not conflate an observed missing bucket with missing reference residual.
                buckets.append(('UNKNOWN_RESIDUAL',residual))
            else:buckets.append(('UNKNOWN_REGION',residual))
        info=lookup[product]
        for r in g.to_dict('records'):
            for region,share in buckets:
                q=float(r['Forecast_Qty'])*share
                kind='GEOGRAPHIC' if region in GEOGRAPHIC else 'UNKNOWN' if region.startswith('UNKNOWN_') else 'NON_GEOGRAPHIC'
                if q==0:disposition,reason='EXCLUDED','EXACT_ZERO_QUANTITY'
                elif q<=1e-9:disposition,reason='EXCLUDED','NUMERICAL_DUST_RETAINED'
                elif kind!='GEOGRAPHIC':disposition,reason='EXCLUDED',kind+'_OUTSIDE_GEOGRAPHIC_SCOPE_PENDING_CONFIRMATION'
                elif info['existing_nonphysical_exclusion']:disposition,reason='EXCLUDED','EXISTING_NONPHYSICAL_SCOPE_PENDING_CONFIRMATION'
                else:disposition,reason='HOLD',';'.join(info['flow_blockers'] or ['SCOPE_AND_EXISTING_ASSUMPTIONS_APPROVAL_PENDING'])
                rows.append({'Product_ID':product,'Forecast_Week':r['Forecast_Week'],'Region':region,'Region_Scope':kind,
                             'Product_Forecast_Qty':float(r['Forecast_Qty']),'Historical_Region_Share':share,'Regional_Forecast_Qty':q,
                             'Disposition':disposition,'Reason':reason,'Simulation_Eligible_Flag':False,'Approval_Status':'PENDING'})
    ledger=pd.DataFrame(rows)
    expected=f.set_index(['Product_ID','Forecast_Week']).Forecast_Qty.sort_index()
    actual=ledger.groupby(['Product_ID','Forecast_Week']).Regional_Forecast_Qty.sum().sort_index()
    if not actual.index.equals(expected.index) or not np.isclose(actual,expected,atol=1e-6,rtol=0).all():
        raise StagingError('CONSERVATION','Allocation does not conserve every saved product-week quantity.')
    return ledger,float(abs(actual-expected).max())
