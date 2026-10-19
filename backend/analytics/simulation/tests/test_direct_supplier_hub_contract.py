"""Synthetic evidence only; no pipelines, engine runs or production file writes."""
import json
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_hub_contract import (
    ASSUMPTION_COLUMNS, CONFIG_COLUMNS, GROUP_COLUMNS, LANE_COLUMNS, SCENARIO_ID,
    SUPPLIER_COLUMNS, TOPOLOGY, draft_topology_config, empty_inbound_lanes,
    validate_direct_supplier_hub_contract,
)
from analytics.data_preparation import simulation_input_builder as builder
from analytics.simulation.tests.current_fixtures import demand_df, policy_df, mapping_df, product_df, lead_rules
from analytics.simulation.validation import blockers, validate_simulation_inputs


class DirectSupplierHubContractTests(unittest.TestCase):
    def setUp(self):
        # All numbers and references below are synthetic test values, never rates
        # or assumptions proposed for MedTek. No example fixture is persisted.
        self.config = draft_topology_config()
        self.config.loc[0, 'Receiving_Hubs_JSON'] = '["MANILA", "CEBU"]'
        for role in ('Client', 'Adviser'):
            self.config.loc[0, f'{role}_Approval_Status'] = 'APPROVED'
            self.config.loc[0, f'{role}_Approval_Reference'] = 'TEST_ONLY_APPROVAL'
            self.config.loc[0, f'{role}_Approved_By'] = 'TEST_ONLY_APPROVER'
        self.config.loc[0, 'Approval_Scope_Reference'] = 'TEST_ONLY_SCOPE_VERSION_1'
        self.suppliers = pd.DataFrame([dict(Supplier_ID='S_TEST', Supplier_Origin_ID='ORIGIN_TEST',
                                           Origin_Description='Synthetic supplier origin')])
        self.products = product_df()
        self.groups = pd.DataFrame([dict(Product_Group_ID='G_TEST', Product_ID='P1')])
        self.assumptions = pd.DataFrame([dict(Parameter='TEST_PACKING_RULE', Value='TEST_ONLY',
            Unit='SHIPMENT_RULE', Source='TEST_ONLY_SOURCE', Status='APPROVED', Applied_Flag=False,
            Approval_Reference='TEST_ONLY_APPROVAL', Approved_By='TEST_ONLY_APPROVER')])
        lane = dict.fromkeys(LANE_COLUMNS)
        lane.update(Lane_ID='L_TEST_MANILA', Topology=TOPOLOGY, Origin_Type='SUPPLIER',
            Supplier_ID='S_TEST', Supplier_Origin_ID='ORIGIN_TEST', Receiving_Hub='MANILA',
            Eligible_Product_IDs_JSON='["P1"]', Eligible_Product_Groups_JSON='[]', Transport_Mode='SEA',
            Shipment_Basis='Synthetic shipment', Consolidation_Basis='Synthetic consolidation',
            Chargeable_Quantity_Basis='Synthetic manifest quantity', Freight_Rate=123,
            Freight_Currency='PHP', Freight_Rate_Unit='PER_SHIPMENT',
            Freight_Calculation_Basis='Synthetic flat shipment fixture', Cost_Reference_Class='SUPPLIER_INBOUND_LANE',
            Supplier_Processing_Days=3, Transport_Days=7, Customs_Days=2,
            Duties_Boundary='SEPARATE', Duties_Cost=8, Duties_Evidence='TEST_ONLY_DUTIES',
            Brokerage_Boundary='INCLUDED_IN_FREIGHT', Brokerage_Evidence='TEST_ONLY_BROKERAGE',
            Receiving_Boundary='SEPARATE', Receiving_Cost=9, Receiving_Evidence='TEST_ONLY_RECEIVING',
            Boundary_Cost_Basis='Synthetic amounts in Freight_Currency per shipment',
            Landed_Cost_Overlap_Review_Reference='TEST_ONLY_NO_OVERLAP', Evidence_Source='TEST_ONLY_SUPPLIER_QUOTE',
            Approval_Status='APPROVED', Approval_Reference='TEST_ONLY_APPROVAL', Approved_By='TEST_ONLY_APPROVER',
            Assumption_Parameters_JSON='["TEST_PACKING_RULE"]')
        self.lanes = pd.DataFrame([lane, dict(lane, Lane_ID='L_TEST_CEBU', Receiving_Hub='CEBU')])

    def validate(self, **kwargs):
        inputs = dict(config=self.config, lanes=self.lanes, supplier_origins=self.suppliers,
                      product_master=self.products, product_groups=self.groups, assumption_register=self.assumptions)
        inputs.update(kwargs)
        return validate_direct_supplier_hub_contract(**inputs)

    def failed(self, result):
        return set(blockers(result.report).Check_ID)

    def test_complete_contract_is_never_operational_or_active(self):
        result = self.validate()
        self.assertEqual(result.contract_status, 'COMPLETE', result.report.to_string())
        self.assertEqual(result.topology_status, 'INACTIVE')
        self.assertEqual(result.operational_status, 'NOT_READY')
        self.assertTrue(result.activation_blockers)

    def test_draft_contains_no_inferred_evidence_and_blocks(self):
        draft = draft_topology_config()
        self.assertEqual(tuple(draft.columns), CONFIG_COLUMNS)
        self.assertEqual(draft.iloc[0].Scenario_ID, SCENARIO_ID)
        self.assertFalse(draft.iloc[0].Active_Flag)
        self.assertEqual(draft.iloc[0].Receiving_Hubs_JSON, '[]')
        result = self.validate(config=draft, lanes=empty_inbound_lanes())
        self.assertEqual(result.contract_status, 'NOT_READY')
        self.assertTrue({'LANES_REQUIRED', 'CLIENT_TOPOLOGY_APPROVAL', 'ADVISER_TOPOLOGY_APPROVAL',
                         'DESIGNATED_RECEIVING_HUBS', 'APPROVAL_SCOPE'}.issubset(self.failed(result)))

    def test_each_required_column_has_explicit_blocker(self):
        for argument, frame, columns, code in [
            ('config', self.config, CONFIG_COLUMNS, 'CONFIG_COLUMNS'),
            ('lanes', self.lanes, LANE_COLUMNS, 'LANES_COLUMNS'),
            ('supplier_origins', self.suppliers, SUPPLIER_COLUMNS, 'SUPPLIER_ORIGINS_COLUMNS'),
            ('product_master', self.products, ('Product_ID', 'Simulation_Use'), 'PRODUCT_MASTER_COLUMNS'),
            ('product_groups', self.groups, GROUP_COLUMNS, 'PRODUCT_GROUPS_COLUMNS'),
            ('assumption_register', self.assumptions, ASSUMPTION_COLUMNS, 'ASSUMPTIONS_COLUMNS'),
        ]:
            for column in columns:
                with self.subTest(argument=argument, column=column):
                    self.assertIn(code, self.failed(self.validate(**{argument: frame.drop(columns=column)})))

    def test_every_lane_field_handles_missing_values_without_exception(self):
        optional = {'Zero_Lead_Time_Evidence', 'Brokerage_Cost'}
        for field in set(LANE_COLUMNS) - optional:
            with self.subTest(field=field):
                lanes = self.lanes.astype(object).copy()
                lanes.loc[0, field] = pd.NA
                self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')

    def test_missing_numeric_data_never_becomes_zero(self):
        for field in ('Freight_Rate', 'Supplier_Processing_Days', 'Transport_Days', 'Customs_Days',
                      'Duties_Cost', 'Receiving_Cost'):
            for value in (None, '', float('nan'), float('inf'), -1, True):
                with self.subTest(field=field, value=value):
                    lanes = self.lanes.astype(object).copy(); lanes.loc[0, field] = value
                    self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')

    def test_zero_freight_and_transport_block(self):
        for field in ('Freight_Rate', 'Transport_Days'):
            lanes = self.lanes.copy(); lanes.loc[0, field] = 0
            self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')

    def test_explicit_zero_processing_or_customs_requires_evidence(self):
        for field in ('Supplier_Processing_Days', 'Customs_Days'):
            lanes = self.lanes.copy(); lanes.loc[0, field] = 0
            self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')
            lanes.loc[0, 'Zero_Lead_Time_Evidence'] = 'TEST_ONLY_ZERO_JUSTIFICATION'
            self.assertEqual(self.validate(lanes=lanes).contract_status, 'COMPLETE')

    def test_invalid_supplier_hub_product_mode_and_rate_references(self):
        for field, value, suffix in [
            ('Supplier_ID', 'UNKNOWN', 'SUPPLIER_ORIGIN'), ('Supplier_Origin_ID', 'UNKNOWN', 'SUPPLIER_ORIGIN'),
            ('Receiving_Hub', 'ILOILO', 'RECEIVING_HUB'), ('Receiving_Hub', 'DAVAO', 'RECEIVING_HUB'),
            ('Eligible_Product_IDs_JSON', '["UNKNOWN"]', 'PRODUCT_REFERENCES'),
            ('Eligible_Product_Groups_JSON', '["UNKNOWN"]', 'GROUP_REFERENCE:UNKNOWN'),
            ('Transport_Mode', 'IMPORT', 'MODE'), ('Origin_Type', 'WAREHOUSE', 'TOPOLOGY'),
            ('Cost_Reference_Class', 'TRANSFER_REPLENISHMENT', 'SUPPLIER_FREIGHT_EVIDENCE'),
            ('Freight_Rate_Unit', 'UNKNOWN', 'FREIGHT_UNIT'), ('Freight_Currency', 'unknown', 'FREIGHT_CURRENCY'),
        ]:
            with self.subTest(field=field, value=value):
                lanes = self.lanes.copy(); lanes.loc[0, field] = value
                self.assertIn(f'LANE:L_TEST_MANILA:{suffix}', self.failed(self.validate(lanes=lanes)))

    def test_stock_transfer_sources_are_never_accepted_as_supplier_quotes(self):
        for source in ('STOCK_TRANSFER_HISTORY', 'STOCKTRANSFER_MODEL_READY_FINAL.xlsx',
                       'data/outputs/simulation_inputs/SIM_ROUTE_PARAMETER_MASTER.csv', 'MANILA_TO_SATELLITE'):
            with self.subTest(source=source):
                lanes = self.lanes.copy(); lanes.loc[0, 'Evidence_Source'] = source
                self.assertIn('LANE:L_TEST_MANILA:SUPPLIER_FREIGHT_EVIDENCE', self.failed(self.validate(lanes=lanes)))

    def test_groups_require_supplied_eligible_members_and_allow_group_selection(self):
        lanes = self.lanes.copy()
        lanes['Eligible_Product_IDs_JSON'] = '[]'; lanes['Eligible_Product_Groups_JSON'] = '["G_TEST"]'
        self.assertEqual(self.validate(lanes=lanes).contract_status, 'COMPLETE')
        self.assertEqual(self.validate(lanes=lanes, product_groups=None).contract_status, 'NOT_READY')
        groups = self.groups.copy(); groups.loc[0, 'Product_ID'] = 'UNKNOWN'
        self.assertEqual(self.validate(lanes=lanes, product_groups=groups).contract_status, 'NOT_READY')
        products = self.products.copy(); products.loc[0, 'Simulation_Use'] = 'EXCLUDE_PHYSICAL_SIM'
        self.assertEqual(self.validate(product_master=products).contract_status, 'NOT_READY')

    def test_malformed_empty_duplicate_json_selection_blocks(self):
        for value in ('P1', '{}', '[null]', '[1]', '[""]', '["P1","P1"]', None, ['P1']):
            with self.subTest(value=value):
                lanes = self.lanes.copy(); lanes.at[0, 'Eligible_Product_IDs_JSON'] = value
                self.assertIn('LANE:L_TEST_MANILA:PRODUCT_SELECTION', self.failed(self.validate(lanes=lanes)))
        lanes = self.lanes.copy(); lanes.loc[0, 'Eligible_Product_IDs_JSON'] = '[]'
        self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')

    def test_unapproved_or_applied_assumptions_block(self):
        for field, value in [('Status', 'PROPOSED_PENDING_ADVISER_APPROVAL'), ('Status', 'CLIENT_PROVIDED'),
                             ('Applied_Flag', True), ('Applied_Flag', 'unknown'), ('Value', None),
                             ('Source', ''), ('Approval_Reference', ''), ('Approved_By', '')]:
            with self.subTest(field=field):
                assumptions = self.assumptions.astype(object).copy(); assumptions.loc[0, field] = value
                self.assertIn('LANE:L_TEST_MANILA:ASSUMPTION:TEST_PACKING_RULE',
                              self.failed(self.validate(assumption_register=assumptions)))
        self.assertEqual(self.validate(assumption_register=None).contract_status, 'NOT_READY')

    def test_unknown_assumption_and_missing_declaration_block(self):
        for value in ('["UNKNOWN"]', '', '{}'):
            lanes = self.lanes.copy(); lanes.loc[0, 'Assumption_Parameters_JSON'] = value
            self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')
        lanes = self.lanes.copy(); lanes['Assumption_Parameters_JSON'] = '[]'
        self.assertEqual(self.validate(lanes=lanes, assumption_register=None).contract_status, 'COMPLETE')

    def test_client_and_adviser_approval_are_independently_required(self):
        for role in ('Client', 'Adviser'):
            for field, value in [('Approval_Status', 'CLIENT_PROVIDED'), ('Approval_Status', 'PENDING'),
                                 ('Approval_Reference', ''), ('Approved_By', '')]:
                config = self.config.copy(); config.loc[0, f'{role}_{field}'] = value
                self.assertIn(f'{role.upper()}_TOPOLOGY_APPROVAL', self.failed(self.validate(config=config)))
        lanes = self.lanes.copy(); lanes.loc[0, 'Approval_Status'] = 'PROPOSED_PENDING_APPROVAL'
        self.assertIn('LANE:L_TEST_MANILA:APPROVAL', self.failed(self.validate(lanes=lanes)))

    def test_activation_and_existing_scenario_identity_cannot_be_used(self):
        for value in (True, 'TRUE', None, 'unknown'):
            config = self.config.astype(object).copy(); config.loc[0, 'Active_Flag'] = value
            result = self.validate(config=config)
            self.assertIn('ACTIVATION_FORBIDDEN_PHASE_2A', self.failed(result))
            self.assertEqual(result.topology_status, 'INACTIVE')
        config = self.config.copy(); config.loc[0, 'Scenario_ID'] = 'DECENTRALIZED'
        self.assertIn('PROPOSAL_IDENTITY', self.failed(self.validate(config=config)))
        config = pd.concat([self.config, self.config], ignore_index=True)
        self.assertIn('CONFIG_SINGLE_PROPOSAL', self.failed(self.validate(config=config)))

    def test_designated_hubs_and_lane_coverage(self):
        for value in ('[]', '["CEBU"]', '["MANILA"]', '["MANILA","ILOILO"]', '["MANILA","CEBU","CEBU"]'):
            config = self.config.copy(); config.loc[0, 'Receiving_Hubs_JSON'] = value
            self.assertIn('DESIGNATED_RECEIVING_HUBS', self.failed(self.validate(config=config)))
        self.assertIn('DESIGNATED_HUB_LANE_COVERAGE', self.failed(self.validate(lanes=self.lanes.iloc[:1])))

    def test_duplicate_keys_and_overlapping_lane_product_scopes_block(self):
        for argument, frame, code in [('lanes', self.lanes, 'LANES_KEYS'),
                                      ('supplier_origins', self.suppliers, 'SUPPLIER_ORIGINS_KEYS'),
                                      ('product_master', self.products, 'PRODUCT_MASTER_KEYS'),
                                      ('product_groups', self.groups, 'PRODUCT_GROUPS_KEYS'),
                                      ('assumption_register', self.assumptions, 'ASSUMPTIONS_KEYS')]:
            duplicate = pd.concat([frame, frame.iloc[:1]], ignore_index=True)
            self.assertIn(code, self.failed(self.validate(**{argument: duplicate})))
        duplicate = self.lanes.iloc[:1].assign(Lane_ID='OTHER_ID')
        lanes = pd.concat([self.lanes, duplicate], ignore_index=True)
        self.assertTrue(any(code.startswith('LANE_OVERLAP:') for code in self.failed(self.validate(lanes=lanes))))

    def test_boundaries_prevent_double_counting_and_require_evidence(self):
        for component in ('Duties', 'Brokerage', 'Receiving'):
            for boundary, value in [('UNKNOWN', None), ('SEPARATE', None), ('SEPARATE', -1),
                                    ('INCLUDED_IN_FREIGHT', 5), ('INCLUDED_IN_PRODUCT_COST', 0),
                                    ('NOT_APPLICABLE', 0)]:
                lanes = self.lanes.astype(object).copy()
                lanes.loc[0, f'{component}_Boundary'] = boundary; lanes.loc[0, f'{component}_Cost'] = value
                self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')
            lanes = self.lanes.copy(); lanes.loc[0, f'{component}_Evidence'] = ''
            self.assertEqual(self.validate(lanes=lanes).contract_status, 'NOT_READY')

    def test_no_input_mutation_or_existing_configuration_changes(self):
        frames = [self.config, self.lanes, self.suppliers, self.products, self.groups, self.assumptions]
        copies = [frame.copy(deep=True) for frame in frames]
        existing = builder.build_scenario_config()
        self.validate()
        for frame, original in zip(frames, copies):
            assert_frame_equal(frame, original)
        assert_frame_equal(builder.build_scenario_config(), existing)
        self.assertEqual(set(existing.Scenario), {'CENTRALIZED', 'DECENTRALIZED'})
        self.assertEqual(existing.loc[existing.Scenario.eq('DECENTRALIZED'), 'Network_Flow'].iloc[0],
                         'SUPPLIER->MANILA->SATELLITE->CUSTOMER;MANILA_FALLBACK_FOR_NON_STOCKED_PRODUCTS')
        policies = policy_df()
        report = validate_simulation_inputs(demand_df(), policies, mapping_df(), product_df(),
                                            client_lead_time_rules=lead_rules())
        self.assertTrue(blockers(report).empty, blockers(report).to_string())
        policies.loc[2, 'Replenishment_Source'] = 'SUPPLIER_DIRECT_TO_HUB'
        report = validate_simulation_inputs(demand_df(), policies, mapping_df(), product_df(),
                                            client_lead_time_rules=lead_rules())
        self.assertIn('NO_DIRECT_SUPPLIER_TO_SATELLITE_REPLENISHMENT', set(blockers(report).Check_ID))


if __name__ == '__main__':
    unittest.main()
