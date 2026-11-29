"""Current forecast-plan/monthly-target validation, replacing obsolete (s,S) fixtures.

NaN reorder points are intentional for forecast-driven imports. Assertions target
current required initial inventory, 60-day imports and satellite (R,S) boundaries;
production validation is unchanged.
"""
import unittest
from analytics.simulation.validation import blockers, validate_simulation_inputs
from analytics.simulation.tests.current_fixtures import demand_df, policy_df, mapping_df, product_df, lead_rules


def validate(demand=None, policy=None, products=None):
    return validate_simulation_inputs(demand_df() if demand is None else demand,
        policy_df() if policy is None else policy, mapping_df(), product_df() if products is None else products,
        client_lead_time_rules=lead_rules())


class ValidationTests(unittest.TestCase):
    def check_failed(self, report, code):
        self.assertIn(code, set(blockers(report).Check_ID))
        self.assertEqual(report.loc[report.Check_ID.eq(code), 'Status'].iloc[0], 'FAIL')

    def test_valid_minimal_inputs_have_no_blockers(self):
        report=validate()
        self.assertTrue(blockers(report).empty, blockers(report).to_string())

    def test_empty_demand_blocks(self):
        self.check_failed(validate(demand=demand_df().iloc[:0]), 'DEMAND_NOT_EMPTY')

    def test_interco_cannot_be_fake_geographic_region(self):
        d=demand_df();d.loc[0,'Region']='INTERCO'
        self.check_failed(validate(demand=d), 'GEOGRAPHIC_REGIONS_ONLY')

    def test_satellite_target_cannot_double_count_two_month_stock(self):
        p=policy_df();p.loc[2,'Order_Up_To_S']*=2
        self.check_failed(validate(policy=p),'SATELLITE_MONTHLY_RS_POLICY')

    def test_missing_satellite_safety_stock_returns_explicit_fail(self):
        p=policy_df();p.loc[2,'Safety_Stock']=None
        self.check_failed(validate(policy=p),'SATELLITE_MONTHLY_RS_POLICY')

    def test_missing_order_up_to_returns_explicit_fail(self):
        p=policy_df();p.loc[2,'Order_Up_To_S']=None
        self.check_failed(validate(policy=p),'SATELLITE_MONTHLY_RS_POLICY')

    def test_missing_replenishment_lead_time_returns_explicit_fail(self):
        p=policy_df();p.loc[0,'Replenishment_Lead_Time_Days']=None
        self.check_failed(validate(policy=p),'REQUIRED_REPLENISHMENT_LEAD_TIME_POSITIVE')
        self.check_failed(validate(policy=p),'CENTRALIZED_SUPPLIER_TO_MANILA_60_DAYS')

    def test_each_required_numeric_inventory_field_blocks_validation(self):
        for index, field, code in [(0,'Replenishment_Lead_Time_Days','REQUIRED_REPLENISHMENT_LEAD_TIME_POSITIVE'),
                                  (0,'Initial_Inventory','REQUIRED_INITIAL_INVENTORY_VALID'),
                                  (2,'Order_Up_To_S','SATELLITE_MONTHLY_RS_POLICY'),
                                  (2,'Safety_Stock','SATELLITE_MONTHLY_RS_POLICY')]:
            with self.subTest(field=field):
                p=policy_df();p.loc[index,field]=None
                self.check_failed(validate(policy=p),code)

    def test_missing_initial_inventory_returns_numeric_fail(self):
        p=policy_df();p.loc[0,'Initial_Inventory']=None
        self.check_failed(validate(policy=p),'REQUIRED_INITIAL_INVENTORY_VALID')

    def test_all_required_numeric_defects_remain_blockers(self):
        p=policy_df();p.loc[0,['Initial_Inventory','Replenishment_Lead_Time_Days']]=None
        p.loc[2,['Order_Up_To_S','Safety_Stock']]=None
        report=validate(policy=p)
        for code in ['REQUIRED_INITIAL_INVENTORY_VALID','REQUIRED_REPLENISHMENT_LEAD_TIME_POSITIVE','SATELLITE_MONTHLY_RS_POLICY']:
            self.check_failed(report,code)

    def test_decentralized_manila_cannot_use_stock_transfer_lead_time(self):
        p=policy_df();p.loc[1,'Replenishment_Source']='MANILA_STOCK_TRANSFER'
        p.loc[1,'Replenishment_Lead_Time_Days']=1.5
        self.check_failed(validate(policy=p),'DECENTRALIZED_MANILA_IMPORT_RULE')

    def test_unapproved_product_cannot_enter_simulation(self):
        p=product_df();p.loc[0,'Simulation_Use']='EXCLUDE_PHYSICAL_SIM'
        self.check_failed(validate(products=p),'PRODUCT_ELIGIBILITY_CROSSCHECK')


if __name__=='__main__':unittest.main()
