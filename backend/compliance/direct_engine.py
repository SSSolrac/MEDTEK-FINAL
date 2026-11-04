"""Adviser network engine: explicit direct supplier receipts; no inferred route data.

Uses the established customer routing, FIFO backorders, delivery and KPI event
identities. Legacy Manila-transfer implementation stays unchanged.
"""
import math
import pandas as pd
from analytics.simulation.engine import (MedTekSimulation,SimulationInputError,
    ACTIVE_LOGISTICS_HUBS,CENTRALIZED,DECENTRALIZED,CENTRAL_HUB,_as_bool)
from services.scenario_repository import identity

VERSION='ADVISER_DIRECT_HUB_V1'

def number(value,label,*,positive=False):
    if isinstance(value,(bool,type(None))):raise SimulationInputError(f'{label}: explicit finite quantity/duration required')
    try:n=float(value)
    except (TypeError,ValueError):raise SimulationInputError(f'{label}: numeric input required') from None
    if not math.isfinite(n) or n<0 or positive and n<=0:raise SimulationInputError(f'{label}: invalid quantity/duration')
    return n

class DirectHubSimulation(MedTekSimulation):
    def __init__(self,*,supplier_routes,**kwargs):
        self.supplier_routes=supplier_routes.copy()
        self._orders=set();self._receipts=set();self._scheduled=False
        super().__init__(**kwargs)
        # Precompute and validate all opening exposure before scheduling any event.
        self.direct_plan,self.opening_coverage=self.build_direct_plan()
        self._plan_by_id={row['Shipment_ID']:row for row in self.direct_plan.to_dict('records')}
        for row in self.demand[['Product_ID','Region']].drop_duplicates().to_dict('records'):
            for allocation in self.resolve_region_allocations(row['Region'],row['Product_ID']):
                hub=allocation['Fulfillment_Hub'];mode,_=self._customer_delivery_mode(fulfillment_hub=hub,region=row['Region'])
                self._lead_time_rule('MANILA_TO_CUSTOMER' if hub=='MANILA' else 'SATELLITE_TO_CUSTOMER',mode)

    @staticmethod
    def _prepare_demand(demand):
        required={'Product_ID','Region','Forecast_Week','Regional_Forecast_Qty','Simulation_Eligible_Flag'}
        if not required<=set(demand) or demand.empty:raise SimulationInputError('DIRECT_DEMAND_SCHEMA')
        f=demand.copy()
        if not f.Simulation_Eligible_Flag.map(_as_bool).all():raise SimulationInputError('DIRECT_DEMAND_REQUIRES_EXPLICIT_ADMITTED_SCOPE')
        if f[['Product_ID','Region']].isna().any().any():raise SimulationInputError('DIRECT_DEMAND_IDENTITY')
        if any(not isinstance(v,str) or not v.strip() or v!=v.strip() for v in f.Product_ID):raise SimulationInputError('DIRECT_DEMAND_PRODUCT_ID')
        f['Forecast_Week']=pd.to_datetime(f.Forecast_Week,errors='raise')
        if not f.Forecast_Week.dt.dayofweek.eq(6).all() or not f.Forecast_Week.eq(f.Forecast_Week.dt.normalize()).all():raise SimulationInputError('DIRECT_DEMAND_WEEK_CALENDAR')
        f['Regional_Forecast_Qty']=[number(v,'Regional_Forecast_Qty') for v in f.Regional_Forecast_Qty]
        if f.duplicated(['Product_ID','Region','Forecast_Week']).any():raise SimulationInputError('DIRECT_DUPLICATE_DEMAND')
        return f.sort_values(['Forecast_Week','Product_ID','Region']).reset_index(drop=True)

    def _validate_inputs(self):
        required={'Scenario','Product_ID','Hub_ID','Initial_Inventory','Initial_On_Order',
            'Initial_Backorder','Base_UOM','Policy_Ready_Flag','Required_Policy_Flag','Replenishment_Source',
            'Replenishment_Lead_Time_Days','Lead_Time_Source'}
        if not required<=set(self.inventory_policy):raise SimulationInputError('DIRECT_POLICY_FIELDS_MISSING: '+str(sorted(required-set(self.inventory_policy))))
        p=self.inventory_policy
        from services.scenario_coverage import flag
        local=p[p.Scenario.eq(self.scenario)]
        if local.Required_Policy_Flag.map(flag).isna().any() or local.Policy_Ready_Flag.map(flag).isna().any():raise SimulationInputError('DIRECT_POLICY_UNKNOWN_FLAGS')
        p=p[p.Scenario.eq(self.scenario)&p.Required_Policy_Flag.map(_as_bool)]
        if p.empty or p.duplicated(['Product_ID','Hub_ID']).any():raise SimulationInputError('DIRECT_POLICY_EMPTY_OR_DUPLICATE')
        if not p.Policy_Ready_Flag.map(_as_bool).all() or not p.Replenishment_Source.eq('SUPPLIER_DIRECT').all():raise SimulationInputError('DIRECT_POLICY_NOT_READY_OR_WRONG_SOURCE')
        if not set(p.Hub_ID)<=ACTIVE_LOGISTICS_HUBS or self.scenario==CENTRALIZED and set(p.Hub_ID)!={CENTRAL_HUB}:raise SimulationInputError('DIRECT_POLICY_INVALID_HUB')
        if p.Base_UOM.isna().any() or p.Base_UOM.astype(str).str.strip().eq('').any() or p.groupby('Product_ID').Base_UOM.nunique().gt(1).any():raise SimulationInputError('DIRECT_BASE_UOM_AMBIGUOUS')
        for row in p.to_dict('records'):
            for key in ['Initial_Inventory','Initial_On_Order','Initial_Backorder','Replenishment_Lead_Time_Days']:number(row[key],key)
            if row['Initial_On_Order']!=0 or row['Initial_Backorder']!=0:raise SimulationInputError('OPENING_COMMITMENT_LEDGER_REQUIRED: cannot infer opening shipments/customer orders')
        r=self.supplier_routes
        fields={'Scenario','Product_ID','Hub_ID','Origin','Lead_Time_Days','Transport_Mode','Source_SHA256','Status'}
        if not fields<=set(r):raise SimulationInputError('DIRECT_SUPPLIER_ROUTE_FIELDS_MISSING')
        r=r[r.Scenario.eq(self.scenario)]
        if r.duplicated(['Product_ID','Hub_ID']).any():raise SimulationInputError('DUPLICATE_DIRECT_SUPPLIER_ROUTE')
        self.direct_routes={}
        for row in r.to_dict('records'):
            if row['Hub_ID'] not in ACTIVE_LOGISTICS_HUBS or row['Origin']!='SUPPLIER' or row['Status']!='APPROVED':raise SimulationInputError('INVALID_OR_UNAPPROVED_SUPPLIER_EDGE')
            import re
            if not isinstance(row['Source_SHA256'],str) or not re.fullmatch('[a-f0-9]{64}',row['Source_SHA256']) or not isinstance(row['Transport_Mode'],str) or not row['Transport_Mode'].strip():raise SimulationInputError('SUPPLIER_ROUTE_EVIDENCE_OR_MODE_MISSING')
            row['Lead_Time_Days']=number(row['Lead_Time_Days'],'Lead_Time_Days')
            self.direct_routes[(str(row['Product_ID']),row['Hub_ID'])]=row
        for row in p.to_dict('records'):
            key=(str(row['Product_ID']),row['Hub_ID']);route=self.direct_routes.get(key)
            if route is None:raise SimulationInputError('DIRECT_SUPPLIER_ROUTE_UNAVAILABLE: '+str(key))
            if number(row['Replenishment_Lead_Time_Days'],'policy lead')!=route['Lead_Time_Days']:raise SimulationInputError('DIRECT_ROUTE_POLICY_LEAD_MISMATCH')
        if self.scenario==DECENTRALIZED:self._validate_decentralized_mapping()
        if not self.demand.Region.isin({'NCR','NORTH LUZON','CENTRAL LUZON','SOUTH LUZON','NORTH VISAYAS','SOUTH VISAYAS','MINDANAO'}).all():raise SimulationInputError('NON_GEOGRAPHIC_DEMAND_MUST_STAY_IN_ACCOUNTING_LEDGER')

    @staticmethod
    def _prepare_client_lead_time_rules(rules):
        if rules is None or rules.empty:raise SimulationInputError('DIRECT_CUSTOMER_ROUTE_DURATIONS_REQUIRED')
        if rules.duplicated(['Movement_Class','Transport_Mode']).any():raise SimulationInputError('DUPLICATE_CUSTOMER_DURATION_RULE')
        return MedTekSimulation._prepare_client_lead_time_rules(rules)

    def _lead_time_rule(self,movement_class,mode):
        rule=self._lead_time_rules.get((movement_class,mode))
        if rule is None:raise SimulationInputError('DIRECT_CUSTOMER_ROUTE_DURATION_UNAVAILABLE: '+movement_class+'/'+mode)
        low=number(rule['min'],'customer min',positive=True);high=number(rule['max'],'customer max',positive=True);expected=number(rule['expected'],'customer expected',positive=True)
        if not low<=expected<=high or rule['distribution'] not in {'FIXED','UNIFORM'}:raise SimulationInputError('INVALID_CUSTOMER_DURATION_RULE')
        if rule['distribution']=='FIXED' and not low==high==expected:raise SimulationInputError('FIXED_CUSTOMER_DURATION_MUST_BE_EXPLICIT')
        return rule

    def _build_inventory(self):
        p=self.inventory_policy
        for _,row in p[p.Scenario.eq(self.scenario)&p.Required_Policy_Flag.map(_as_bool)].iterrows():
            state=self._policy_row_to_state(row);self.inventory[(state.product_id,state.hub_id)]=state

    def build_direct_plan(self):
        allocations=[]
        for row in self.demand.to_dict('records'):
            q=number(row['Regional_Forecast_Qty'],'Regional_Forecast_Qty')
            routes=self.resolve_region_allocations(row['Region'],row['Product_ID'])
            if not math.isclose(sum(x['Allocation_Share'] for x in routes),1.,rel_tol=0,abs_tol=1e-8):raise SimulationInputError('DIRECT_ALLOCATION_CONSERVATION')
            for a in routes:
                hub=a['Fulfillment_Hub'];key=(str(row['Product_ID']),hub)
                if key not in self.inventory:raise SimulationInputError('DIRECT_FALLBACK_INVENTORY_MISSING')
                if key not in self.direct_routes:raise SimulationInputError('DIRECT_SUPPLIER_ROUTE_UNAVAILABLE: '+str(key))
                allocations.append({'Product_ID':key[0],'Hub_ID':hub,'Forecast_Week':row['Forecast_Week'],'Quantity':q*number(a['Allocation_Share'],'share')})
        if not allocations:raise SimulationInputError('DIRECT_DEMAND_EMPTY')
        grouped=pd.DataFrame(allocations).groupby(['Product_ID','Hub_ID','Forecast_Week'],as_index=False).Quantity.sum()
        rows=[];opening={key:0. for key in self.inventory}
        for r in grouped.to_dict('records'):
            r['Quantity']=number(r['Quantity'],'grouped direct quantity')
            if r['Quantity']==0:continue
            key=(str(r['Product_ID']),r['Hub_ID']);route=self.direct_routes[key]
            day=float((pd.Timestamp(r['Forecast_Week'])-self.start_date).days)
            r['Forecast_Week']=pd.Timestamp(r['Forecast_Week']).date().isoformat()
            row=dict(r,Demand_Day=day,Lead_Time_Days=route['Lead_Time_Days'],Order_Day=day-route['Lead_Time_Days'],Transport_Mode=route['Transport_Mode'],Route_Source_SHA256=route['Source_SHA256'])
            row['Shipment_ID']=identity(dict(version=VERSION,scenario=self.scenario,**row))
            if row['Order_Day']<0:opening[key]+=r['Quantity']
            else:rows.append(row)
        for key,q in opening.items():
            if q>self.inventory[key].on_hand+1e-9:raise SimulationInputError('DIRECT_INITIAL_COVERAGE_SHORTFALL: '+str(key))
        cols=['Product_ID','Hub_ID','Forecast_Week','Quantity','Demand_Day','Lead_Time_Days','Order_Day','Transport_Mode','Route_Source_SHA256','Shipment_ID']
        return pd.DataFrame(rows,columns=cols).sort_values(['Order_Day','Shipment_ID']),opening

    def _event_row(self,row):
        wanted=self._plan_by_id.get(row['Shipment_ID'])
        if wanted!=row:raise SimulationInputError('DIRECT_SHIPMENT_PLAN_CHANGED')
        return self.inventory[(row['Product_ID'],row['Hub_ID'])]

    def apply_supplier_order(self,row):
        state=self._event_row(row);sid=row['Shipment_ID']
        if sid in self._orders:return
        if self.env.now<row['Order_Day']:raise SimulationInputError('DIRECT_EARLY_ORDER')
        state.on_order+=row['Quantity'];self._orders.add(sid)
        self._log_direct('REPLENISHMENT_ORDER',state,row,state.on_hand)

    def apply_supplier_receipt(self,row):
        state=self._event_row(row);sid=row['Shipment_ID']
        if sid in self._receipts:return
        if sid not in self._orders or self.env.now<row['Demand_Day']:raise SimulationInputError('DIRECT_UNORDERED_OR_EARLY_RECEIPT')
        if state.on_order+1e-9<row['Quantity']:raise SimulationInputError('DIRECT_ON_ORDER_INVARIANT')
        before=state.on_hand;self._advance_availability_clock(state)
        state.on_order=max(0.,state.on_order-row['Quantity']);state.on_hand+=row['Quantity'];self._receipts.add(sid)
        self._log_direct('REPLENISHMENT_RECEIPT',state,row,before)
        self._fulfill_inventory_backorders(state=state,source='SUPPLIER_RECEIPT')

    def _log_direct(self,event,state,row,before):
        self._log_inventory_event(event_type=event,state=state,region=None,quantity=row['Quantity'],requested_qty=None,fulfilled_qty=None,unfulfilled_qty=None,
            inventory_before=before,lead_time_days=row['Lead_Time_Days'],movement_class='SUPPLIER_TO_HUB',transport_mode=row['Transport_Mode'],source='SUPPLIER',
            notes='Direct supplier shipment '+row['Shipment_ID']+'; source '+row['Route_Source_SHA256'],primary_hub=state.hub_id,fallback_flag=False)

    def _order_process(self,row):
        yield self.env.timeout(row['Order_Day']);self.apply_supplier_order(row)
    def _receipt_process(self,row):
        yield self.env.timeout(row['Demand_Day']);self.apply_supplier_receipt(row)
    def schedule_supplier_import_plan(self):
        if self._scheduled:raise SimulationInputError('DIRECT_PLAN_ALREADY_SCHEDULED')
        self._scheduled=True
        rows=self.direct_plan.to_dict('records')
        # Orders before receipts supports explicit zero-duration routes; both before same-day demand.
        for row in rows:self.env.process(self._order_process(row))
        for row in rows:self.env.process(self._receipt_process(row))
    def schedule_inventory_reviews(self):
        # Forecast-driven direct plan is the sole replenishment mechanism; no legacy monthly transfers.
        return
    def _request_satellite_transfer(self,**kwargs):raise SimulationInputError('INTERHUB_TRANSFERS_DISABLED_IN_DIRECT_NETWORK')
    def _place_supplier_replenishment(self,**kwargs):raise SimulationInputError('DIRECT_FORECAST_PLAN_ONLY_NO_DUPLICATE_DYNAMIC_IMPORTS')
