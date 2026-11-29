"""Current client import and monthly satellite policy fixtures (no source files)."""
import pandas as pd
from analytics.data_preparation.simulation_input_builder import (
    _central_import_policy_row, _satellite_coverage_policy_row, build_client_lead_time_rules,
)


def demand_df():
    return pd.DataFrame([dict(Product_ID='P1', Region='NCR', Forecast_Week='2026-01-04',
                             Regional_Forecast_Qty=10., Simulation_Eligible_Flag=True)])


def policy_df():
    rows = [_central_import_policy_row(s, 'P1', 10., 0., True) for s in ['CENTRALIZED', 'DECENTRALIZED']]
    for hub in ['CEBU', 'CDO', 'DAVAO']:
        route = pd.DataFrame([dict(Origin='MANILA', Destination=hub, Movement_Type='TRANSFER_REPLENISHMENT', Transport_Mode='AIR', Historical_Shipment_Count=1)])
        rows.append(_satellite_coverage_policy_row('DECENTRALIZED', 'P1', hub, 1., 0., True, route))
    return pd.DataFrame(rows)


def mapping_df():
    allocations = [('NCR','MANILA',1.),('NORTH LUZON','MANILA',1.),('CENTRAL LUZON','MANILA',1.),
                   ('SOUTH LUZON','MANILA',1.),('NORTH VISAYAS','CEBU',1.),('SOUTH VISAYAS','CEBU',1.),
                   ('MINDANAO','CDO',.5),('MINDANAO','DAVAO',.5)]
    return pd.DataFrame([dict(Scenario='DECENTRALIZED', Region=region, Primary_Hub=hub,
                             Allocation_Share=share, Active_Flag=True, Mapping_Status='APPROVED')
                         for region,hub,share in allocations])


def product_df():
    return pd.DataFrame([dict(Product_ID='P1', Simulation_Use='INCLUDE_PHYSICAL_SIM')])


def lead_rules():
    return build_client_lead_time_rules()
