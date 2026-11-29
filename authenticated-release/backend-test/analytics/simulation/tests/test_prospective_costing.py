"""TEST-ONLY prices, assumptions and acceptances; never MedTek evidence."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import pandas as pd

from analytics.simulation.tests.test_capstone_scenario import CapstoneTests
from analytics.simulation.tests.test_weighted_evaluation import approved_test_rule
from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID
from analytics.simulation.direct_supplier_hub_methodology import workload_fingerprint
from analytics.simulation.scoring_rules import WEIGHTS
from analytics.simulation.recommendation import build_manuscript_recommendation
from services import capstone_simulation as service
from services.capstone_results import costs_for_scenario, records
from services.prospective_costing import (
    ACCEPTED, READY, TRANSPORT, calculate_conditional_cost, cost_event_catalog,
    cost_input_hash, conditional_manifest, canonical, frame_records_digest,
)


def metadata():
    return dict(Evidence_Type='ACADEMICALLY_ACCEPTED_PROSPECTIVE_ESTIMATE',
        Methodology='TEST_ONLY synthetic arithmetic and explicit component ownership',
        Source_Reference='TEST_ONLY_NOT_MEDTEK', Acceptance_Status=ACCEPTED,
        Acceptance_Reference='TEST_ONLY_ACCEPTANCE', Accepted_By='TEST_ONLY_REVIEWER',
        Boundary_Reference='TEST_ONLY_FULL_LOGISTICS_BOUNDARY')


class ProspectiveCostingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = CapstoneTests(); fixture.setUp()
        tables = fixture.tables
        dates = sorted(tables['demand'].Forecast_Week.unique())
        tables['demand']['Forecast_Week'] = tables['demand'].Forecast_Week.map(
            {dates[0]: '2026-01-04', dates[-1]: '2026-12-27'})
        tables['product_master']['UOM'] = 'TEST_UNIT'
        fixture.replan()
        captured = {}
        def capture(tables, events, inventory, scenario):
            captured[scenario] = (events.copy(deep=True), inventory.copy(deep=True))
            return costs_for_scenario(tables, events, inventory, scenario)
        with patch.object(service, 'costs_for_scenario', side_effect=capture):
            baseline = service.compare_capstone(tables, random_seed=73, central_random_seed=42)
        cls.captured = captured
        financial = {name: [] for name in ['prospective_cost_scope', 'prospective_tariffs',
            'prospective_shipments', 'prospective_shipment_lines', 'prospective_product_physics',
            'prospective_product_values', 'prospective_holding_rates', 'prospective_expenses',
            'prospective_cost_acceptance', 'resource_summary']}
        for scenario, (events, inventory) in captured.items():
            catalog = cost_event_catalog(events)
            def row(**kw):
                return dict(Scenario=scenario, **metadata(), **kw)
            for component in sorted(TRANSPORT | {'INVENTORY_HOLDING'}):
                applicable = component == 'INVENTORY_HOLDING' or any(e['Component'] == component for e in catalog)
                financial['prospective_cost_scope'].append(row(Component=component, Hub_ID='NETWORK',
                    Applicability='APPLICABLE' if applicable else 'NOT_APPLICABLE', Included_In_Component='',
                    Cost_Items_JSON=json.dumps([component + '_BUNDLE'] if applicable else [])))
            for hub in sorted(inventory.Hub_ID.unique()):
                for comp in ['FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS']:
                    applicable = comp != 'OTHER_LOGISTICS'
                    financial['prospective_cost_scope'].append(row(Component=comp, Hub_ID=hub,
                        Applicability='APPLICABLE' if applicable else 'NOT_APPLICABLE', Included_In_Component='',
                        Cost_Items_JSON=json.dumps([comp + '_BUNDLE'] if applicable else [])))
                    if applicable:
                        financial['prospective_expenses'].append(row(Charge_ID=comp + ':' + hub, Component=comp,
                            Hub_ID=hub, Cost_Item=comp + '_BUNDLE', Value=10., Unit='PHP_PER_WEEK', Currency='PHP',
                            Quantity=52., Period_Start_Day=0., Period_End_Day=364.))
                financial['resource_summary'].append(dict(Scenario=scenario, Hub_ID=hub, Resource_ID='TEST_WORKER',
                    Busy_Time=80., Available_Time=100., Time_Unit='HOURS', Window_Start_Day=0., Window_End_Day=364.,
                    Demand_Workload_SHA256=workload_fingerprint(tables['demand'], quantity_epsilon=0),
                    Evidence_Source='TEST_ONLY_ACCEPTED_RESOURCE_MODEL', Approval_Status='APPROVED',
                    Approval_Reference='TEST_ONLY', Approved_By='TEST_ONLY'))
            for i, event in enumerate(catalog):
                mode = 'SEA' if event['Transport_Mode'] == 'IMPORT' else event['Transport_Mode']
                identity = f'TEST_SHIPMENT_{i}'
                financial['prospective_shipments'].append(row(Shipment_ID=identity, Charge_ID=identity,
                    Component=event['Component'], Tariff_ID=f'TEST_TARIFF_{i}', Origin=event['Origin'],
                    Destination=event['Destination'], Transport_Mode=mode, Logistics_Provider='TEST_PROVIDER',
                    Release_Or_Order_Day=event['Release_Or_Order_Day'], Receipt_Day=event['Receipt_Day'],
                    Chargeable_Quantity=event['Quantity'] * 2., Chargeable_Unit='KG', Volumetric_KG_Per_CBM=1.,
                    Supplier_ID='S_TEST' if event['Component'] == 'SUPPLIER_INBOUND' else '',
                    Supplier_Origin_ID='ORIGIN_TEST' if event['Component'] == 'SUPPLIER_INBOUND' else ''))
                financial['prospective_shipment_lines'].append(dict(Scenario=scenario, Shipment_ID=identity,
                    Event_Key=event['Event_Key'], Quantity=event['Quantity']))
                financial['prospective_tariffs'].append(row(Tariff_ID=f'TEST_TARIFF_{i}', Component=event['Component'],
                    Origin=event['Origin'], Destination=event['Destination'], Transport_Mode=mode,
                    Logistics_Provider='TEST_PROVIDER', Rate_Unit='PER_SHIPMENT',
                    Unit_Rate=10. if scenario == 'CENTRALIZED' else 20., Currency='PHP',
                    Min_Quantity=0., Max_Quantity=1000., Minimum_Charge_PHP=0., Valid_From_Day=0., Valid_To_Day=1000.,
                    Charge_Boundaries_JSON=json.dumps(dict(FREIGHT='BUNDLED', DUTIES='NOT_APPLICABLE',
                        BROKERAGE='NOT_APPLICABLE', RECEIVING='NOT_APPLICABLE', TAX='BUNDLED')),
                    Charge_Boundary_References_JSON=json.dumps({k: 'TEST_ONLY_BOUNDARY_REVIEW' for k in
                        ['FREIGHT', 'DUTIES', 'BROKERAGE', 'RECEIVING', 'TAX']}),
                    Supplier_ID='S_TEST' if event['Component'] == 'SUPPLIER_INBOUND' else '',
                    Supplier_Origin_ID='ORIGIN_TEST' if event['Component'] == 'SUPPLIER_INBOUND' else '',
                    Valuation_Overlap_Reference='TEST_ONLY_COMPONENT_RECONCILIATION'))
            financial['prospective_product_physics'].append(row(Product_ID='P1', UOM='TEST_UNIT',
                Unit_Weight_KG=2., Unit_CBM=.01, Unit='PER_SIMULATION_UOM', Currency='NOT_MONETARY'))
            financial['prospective_product_values'].append(row(Product_ID='P1', UOM='TEST_UNIT',
                Unit_Value=12., Unit='PHP_PER_SIMULATION_UOM', Currency='PHP'))
            financial['prospective_holding_rates'].append(row(Value=.2, Unit='PROPORTION_PER_YEAR', Currency='NOT_MONETARY',
                Excluded_Cost_Items_JSON=json.dumps(['FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'TRANSPORT', 'OTHER_LOGISTICS'])))
            financial['prospective_cost_acceptance'].append(row(Cost_Inputs_SHA256=''))
        tables.update({name: pd.DataFrame(rows) for name, rows in financial.items()})
        tables['decision_rules'] = pd.DataFrame([dict(Rule_JSON=json.dumps(approved_test_rule()))])
        binding = baseline['Decision_Evidence']['Input_Fingerprints']
        tables['decision_acceptance'] = pd.DataFrame([dict(Central_Inputs_SHA256=binding['Central_Inputs_SHA256'],
            Direct_Inputs_SHA256=binding['Direct_Inputs_SHA256'], Conditional_Inputs_SHA256='',
            Conditional_Manifest_Version='PROSPECTIVE_COST_V1', Assumptions_Reference='TEST_ONLY_ASSUMPTIONS',
            Acceptance_Reference='TEST_ONLY_ACCEPTANCE', Accepted_By='TEST_ONLY_REVIEWER', Status=ACCEPTED,
            Incomplete_Order_Lead_Time_Accepted=True)])
        cls.original = tables
        cls.engine_binding = {k: binding[k] for k in ['Central_Inputs_SHA256', 'Direct_Inputs_SHA256']}

    def setUp(self):
        self.tables = deepcopy(self.original)
        self.bind_costs()
        self.bind_pair()

    def bind_costs(self):
        for scenario, (events, inventory) in self.captured.items():
            mask = self.tables['prospective_cost_acceptance'].Scenario.eq(scenario)
            self.tables['prospective_cost_acceptance'].loc[mask, 'Cost_Inputs_SHA256'] = cost_input_hash(
                self.tables, events, inventory, scenario)

    def bind_pair(self):
        binding = conditional_manifest(self.tables, self.engine_binding, 'ALIGNED_FOR_ISOLATED_EVALUATION')
        self.tables['decision_acceptance'].loc[0, 'Conditional_Inputs_SHA256'] = binding['Conditional_Inputs_SHA256']

    def calculate(self, scenario=SCENARIO_ID):
        return calculate_conditional_cost(self.tables, *self.captured[scenario], scenario)

    def test_complete_calculation_reconciles_each_component_and_remains_distinct_from_strict(self):
        for scenario, (events, inventory) in self.captured.items():
            with self.subTest(scenario=scenario):
                result = self.calculate(scenario)
                self.assertEqual(result['Conditional_TLC_Status'], READY, result)
                shipment_count = sum(e['Release_Or_Order_Day'] < 364 for e in cost_event_catalog(events))
                expected = shipment_count * (10. if scenario == 'CENTRALIZED' else 20.)
                expected += len(inventory.Hub_ID.unique()) * 2 * 520.
                expected += inventory.Inventory_Quantity_Day_Area.sum() * 12. * .2 / 365.
                self.assertAlmostEqual(result['Conditional_Total_Logistics_Cost'], expected)
                summary = costs_for_scenario(self.tables, events, inventory, scenario)
                self.assertEqual(summary.TLC_Status.iloc[0], 'NOT_READY')
                self.assertTrue(pd.isna(summary.Total_Logistics_Cost.iloc[0]))
                self.assertEqual(summary.Conditional_TLC_Status.iloc[0], READY)
                json.dumps(records(summary), allow_nan=False)
        self.assertNotEqual(self.calculate()['Conditional_Total_Logistics_Cost'],
                            self.calculate('CENTRALIZED')['Conditional_Total_Logistics_Cost'])

    def test_streamed_record_fingerprint_matches_canonical_list_and_preserves_order(self):
        rows = pd.DataFrame([dict(A=1.25, B='x', C=None), dict(A=2., B='y', C=True)])
        self.assertEqual(frame_records_digest(rows), frame_records_digest(rows.copy(deep=True)))
        self.assertNotEqual(frame_records_digest(rows), frame_records_digest(rows.iloc[::-1]))
        changed = rows.copy(deep=True); changed.loc[0, 'A'] = 1.5
        self.assertNotEqual(frame_records_digest(rows), frame_records_digest(changed))

    def test_aggregate_import_bundle_is_only_valid_for_import_receipt_events(self):
        for scenario in self.captured:
            inbound = (self.tables['prospective_shipments'].Scenario.eq(scenario)
                       & self.tables['prospective_shipments'].Component.eq('SUPPLIER_INBOUND'))
            ids = set(self.tables['prospective_shipments'].loc[inbound, 'Tariff_ID'])
            self.tables['prospective_shipments'].loc[inbound, 'Transport_Mode'] = 'AGGREGATE_IMPORT_BUNDLE'
            tariff_mask = (self.tables['prospective_tariffs'].Scenario.eq(scenario)
                           & self.tables['prospective_tariffs'].Tariff_ID.isin(ids))
            self.tables['prospective_tariffs'].loc[tariff_mask, 'Transport_Mode'] = 'AGGREGATE_IMPORT_BUNDLE'
        self.bind_costs()
        for scenario, (events, inventory) in self.captured.items():
            result = calculate_conditional_cost(self.tables, events, inventory, scenario)
            self.assertEqual(result['Conditional_TLC_Status'], READY, result['Conditional_Cost_Blockers'])

        scenario = 'CENTRALIZED'
        shipment_mask = (self.tables['prospective_shipments'].Scenario.eq(scenario)
                         & self.tables['prospective_shipments'].Component.eq('CUSTOMER_DELIVERY'))
        first = self.tables['prospective_shipments'].loc[shipment_mask].iloc[0]
        self.tables['prospective_shipments'].loc[shipment_mask & self.tables['prospective_shipments'].Shipment_ID.eq(first.Shipment_ID),
                                                 'Transport_Mode'] = 'AGGREGATE_IMPORT_BUNDLE'
        tariff_mask = (self.tables['prospective_tariffs'].Scenario.eq(scenario)
                       & self.tables['prospective_tariffs'].Tariff_ID.eq(first.Tariff_ID))
        self.tables['prospective_tariffs'].loc[tariff_mask, 'Transport_Mode'] = 'AGGREGATE_IMPORT_BUNDLE'
        self.bind_costs()
        result = calculate_conditional_cost(self.tables, *self.captured[scenario], scenario)
        self.assertEqual(result['Conditional_TLC_Status'], 'NOT_READY')
        self.assertIn('EXPLICIT_FREIGHT_MODE_REQUIRED', result['Conditional_Cost_Blockers'])

    def test_real_engine_pair_reaches_conditional_gate_without_strict_promotion(self):
        pair = service.compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(pair['Conditional_Weighted_Evaluation']['evaluation_status'], 'READY', pair)
        self.assertEqual(pair['Decision_Evidence']['Conditional_Preference']['Status'], 'CONDITIONAL_SCENARIO_PREFERENCE')
        self.assertEqual(pair['Weighted_Evaluation']['evaluation_status'], 'NOT_READY')
        self.assertEqual(pair['TLC_Status'], 'NOT_READY')
        self.assertEqual(pair['Final_Recommendation_Status'], 'NOT_READY')
        items = pair['Conditional_Weighted_Evaluation']['scenarios'][0]['items']
        self.assertEqual({i['kpi_code']: i['weight'] for i in items}, WEIGHTS)
        tlc = next(i for i in items if i['kpi_code'] == 'TOTAL_LOGISTICS_COST')
        self.assertEqual(tlc['raw_status'], READY)
        self.assertEqual(tlc['evidence_source'], 'CONDITIONAL_SCENARIO_TOTAL_LOGISTICS_COST')
        costs = pd.DataFrame([s['Cost_Results'][0] for s in pair['Scenarios']])
        costs.Scenario = costs.Scenario.replace({SCENARIO_ID: 'DECENTRALIZED'})
        kpis = pd.DataFrame(pair['Centralized_KPIs'] + pair['Decentralized_KPIs'])
        kpis.Scenario = kpis.Scenario.replace({SCENARIO_ID: 'DECENTRALIZED'})
        strict = build_manuscript_recommendation(costs, kpis, evaluation=pair['Conditional_Weighted_Evaluation'])
        self.assertEqual(strict.status, 'NOT_READY')
        json.dumps(pair, allow_nan=False)

    def test_missing_each_financial_component_is_blocked_even_after_reacceptance(self):
        for name in ['prospective_cost_scope', 'prospective_tariffs', 'prospective_shipments',
                     'prospective_shipment_lines', 'prospective_product_physics', 'prospective_product_values',
                     'prospective_holding_rates', 'prospective_expenses', 'prospective_cost_acceptance']:
            with self.subTest(table=name):
                self.tables = deepcopy(self.original)
                self.tables.pop(name)
                if name != 'prospective_cost_acceptance':
                    self.bind_costs()
                result = self.calculate()
                self.assertEqual(result['Conditional_TLC_Status'], 'NOT_READY', result)
                self.assertIsNone(result['Conditional_Total_Logistics_Cost'])

    def test_invalid_financial_inputs_fail_underlying_validation_not_only_fingerprints(self):
        mutations = [
            ('prospective_tariffs', 'Currency', 'USD'),
            ('prospective_tariffs', 'Unit_Rate', float('inf')),
            ('prospective_tariffs', 'Rate_Unit', 'PER_CONTAINER'),
            ('prospective_tariffs', 'Acceptance_Status', 'PENDING'),
            ('prospective_tariffs', 'Methodology', ''),
            ('prospective_shipments', 'Chargeable_Quantity', 999.),
            ('prospective_shipments', 'Release_Or_Order_Day', 99.),
            ('prospective_shipments', 'Transport_Mode', 'AIR'),
            ('prospective_shipment_lines', 'Quantity', 999.),
            ('prospective_product_physics', 'UOM', 'WRONG_UOM'),
            ('prospective_product_values', 'Currency', 'USD'),
            ('prospective_holding_rates', 'Excluded_Cost_Items_JSON', '[]'),
            ('prospective_expenses', 'Quantity', 53.),
            ('prospective_expenses', 'Period_End_Day', 365.),
        ]
        for name, field, value in mutations:
            with self.subTest(table=name, field=field):
                self.tables = deepcopy(self.original)
                # Mutate only the direct rows, which the assertion evaluates.
                index = self.tables[name].index[self.tables[name].Scenario.eq(SCENARIO_ID)][0]
                self.tables[name].loc[index, field] = value
                if field != 'Unit_Rate' or value != float('inf'):
                    self.bind_costs()
                result = self.calculate()
                self.assertEqual(result['Conditional_TLC_Status'], 'NOT_READY', result)

    def test_duplicate_charges_and_scope_ownership_are_blocked(self):
        expenses = self.tables['prospective_expenses']
        indices = expenses.index[expenses.Scenario.eq(SCENARIO_ID)]
        expenses.loc[indices[1], 'Charge_ID'] = expenses.loc[indices[0], 'Charge_ID']
        self.bind_costs(); self.assertEqual(self.calculate()['Conditional_TLC_Status'], 'NOT_READY')
        self.tables = deepcopy(self.original)
        scope = self.tables['prospective_cost_scope']
        indices = scope.index[scope.Scenario.eq(SCENARIO_ID) & scope.Hub_ID.eq('MANILA')]
        scope.loc[indices[1], 'Cost_Items_JSON'] = scope.loc[indices[0], 'Cost_Items_JSON']
        self.bind_costs(); self.assertEqual(self.calculate()['Conditional_TLC_Status'], 'NOT_READY')

    def test_tariff_and_acceptance_reference_changes_invalidate_previous_binding(self):
        self.tables['prospective_tariffs'].loc[0, 'Unit_Rate'] += 1.
        self.assertEqual(self.calculate()['Conditional_Cost_Blockers'], ['COST_ACCEPTANCE_INPUT_BINDING_MISMATCH'])
        self.bind_costs()  # component reacceptance alone is insufficient for pair acceptance
        pair = service.compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(pair['Decision_Evidence']['Conditional_Preference']['Status'], 'NOT_READY')
        self.assertIn('SCENARIO_ACCEPTANCE_INPUT_BINDING_MISMATCH',
                      pair['Decision_Evidence']['Conditional_Preference']['Blockers'])

    def test_manifest_covers_finances_resources_scales_methodology_and_acceptance(self):
        original = conditional_manifest(self.tables, self.engine_binding, 'ALIGNED_FOR_ISOLATED_EVALUATION')
        for name, column in [('prospective_tariffs', 'Source_Reference'), ('resource_summary', 'Evidence_Source'),
                             ('decision_rules', 'Rule_JSON'), ('decision_acceptance', 'Acceptance_Reference'),
                             ('execution_evidence', 'Plan_Evidence_Source'), ('lanes', 'Evidence_Source')]:
            changed = deepcopy(self.tables); changed[name].loc[0, column] += '_TEST_CHANGE'
            binding = conditional_manifest(changed, self.engine_binding, 'ALIGNED_FOR_ISOLATED_EVALUATION')
            self.assertNotEqual(original['Conditional_Inputs_SHA256'], binding['Conditional_Inputs_SHA256'], name)
        self.assertNotEqual(original['Conditional_Inputs_SHA256'],
            conditional_manifest(self.tables, self.engine_binding, 'INCOMPATIBLE')['Conditional_Inputs_SHA256'])

    def test_scope_cannot_remove_exposed_movements_or_required_labour(self):
        scope = self.tables['prospective_cost_scope']
        for comp in ['CUSTOMER_DELIVERY', 'SUPPLIER_INBOUND', 'LOGISTICS_LABOUR']:
            changed = deepcopy(self.tables)
            mask = changed['prospective_cost_scope'].Scenario.eq(SCENARIO_ID) & changed['prospective_cost_scope'].Component.eq(comp)
            changed['prospective_cost_scope'].loc[mask, 'Applicability'] = 'NOT_APPLICABLE'
            saved = self.tables; self.tables = changed; self.bind_costs()
            self.assertEqual(self.calculate()['Conditional_TLC_Status'], 'NOT_READY')
            self.tables = saved

    def test_missing_resource_and_fixed_scale_still_block_all_seven(self):
        for name in ['resource_summary', 'decision_rules', 'decision_acceptance']:
            with self.subTest(table=name):
                saved = self.tables; self.tables = deepcopy(saved); self.tables.pop(name)
                self.bind_costs()
                if name != 'decision_acceptance':
                    self.bind_pair()
                pair = service.compare_capstone(self.tables, random_seed=73, central_random_seed=42)
                self.assertEqual(pair['Decision_Evidence']['Conditional_Preference']['Status'], 'NOT_READY')
                self.tables = saved

    def test_inclusive_supplier_time_supported_without_component_invention(self):
        lanes = self.tables['lanes']
        fields = ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days']
        lanes['Total_Inbound_Lead_Time_Days'] = lanes[fields].sum(axis=1)
        lanes['Lead_Time_Boundary'] = 'PROCESSING_TRANSPORT_CUSTOMS_TOTAL'
        self.tables['lanes'] = lanes.drop(columns=fields)
        # Changed execution evidence requires new event-bound cost acceptance.
        captured = {}
        def capture(tables, events, inventory, scenario):
            captured[scenario] = (events.copy(), inventory.copy())
            return costs_for_scenario(tables, events, inventory, scenario)
        with patch.object(service, 'costs_for_scenario', side_effect=capture):
            pair = service.compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(pair['Conditional_Weighted_Evaluation']['evaluation_status'], 'NOT_READY')
        # Event keys also change because boundary evidence changed: rebuild the
        # manifest keys by actual event identity, not guessed timing components.
        direct_events, direct_inventory = captured[SCENARIO_ID]
        old = cost_event_catalog(self.captured[SCENARIO_ID][0]); new = cost_event_catalog(direct_events)
        mapping = {a['Event_Key']: b['Event_Key'] for a, b in zip(old, new)}
        lines = self.tables['prospective_shipment_lines']
        mask = lines.Scenario.eq(SCENARIO_ID)
        lines.loc[mask, 'Event_Key'] = lines.loc[mask, 'Event_Key'].map(mapping)
        for scenario, (events, inventory) in captured.items():
            mask = self.tables['prospective_cost_acceptance'].Scenario.eq(scenario)
            self.tables['prospective_cost_acceptance'].loc[mask, 'Cost_Inputs_SHA256'] = cost_input_hash(self.tables, events, inventory, scenario)
        result = calculate_conditional_cost(self.tables, direct_events, direct_inventory, SCENARIO_ID)
        self.assertEqual(result['Conditional_TLC_Status'], READY, result)
        receipts = direct_events[direct_events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        self.assertTrue(receipts.Supplier_Processing_Days.isna().all())

    def test_record_dataframe_manifest_equivalence_and_no_mutation(self):
        before = canonical({k: v.to_dict('records') for k, v in self.tables.items()})
        record_tables = {k: records(v) for k, v in self.tables.items()}
        events, inventory = self.captured[SCENARIO_ID]
        self.assertEqual(cost_input_hash(self.tables, events, inventory, SCENARIO_ID),
                         cost_input_hash(record_tables, events, inventory, SCENARIO_ID))
        self.assertEqual(calculate_conditional_cost(record_tables, events, inventory, SCENARIO_ID)['Conditional_TLC_Status'], READY)
        self.assertEqual(before, canonical({k: v.to_dict('records') for k, v in self.tables.items()}))

    def test_weight_volume_tariffs_and_split_shipment_quantities(self):
        for unit in ['KG', 'CBM']:
            with self.subTest(unit=unit):
                self.tables = deepcopy(self.original)
                shipments = self.tables['prospective_shipments']
                index = shipments.index[shipments.Scenario.eq(SCENARIO_ID)][0]
                shipment = shipments.loc[index].copy()
                tariff_index = self.tables['prospective_tariffs'].index[
                    self.tables['prospective_tariffs'].Scenario.eq(SCENARIO_ID)
                    & self.tables['prospective_tariffs'].Tariff_ID.eq(shipment.Tariff_ID)][0]
                self.tables['prospective_tariffs'].loc[tariff_index, 'Rate_Unit'] = 'PER_' + unit
                shipments.loc[index, 'Chargeable_Unit'] = unit
                if unit == 'CBM':
                    shipments.loc[index, 'Chargeable_Quantity'] *= .01 / 2.
                # One release can be physically split only with explicit unique
                # shipments and exactly conserved, individually weighed lines.
                lines = self.tables['prospective_shipment_lines']
                li = lines.index[lines.Scenario.eq(SCENARIO_ID) & lines.Shipment_ID.eq(shipment.Shipment_ID)][0]
                lines.loc[li, 'Quantity'] /= 2.
                shipments.loc[index, 'Chargeable_Quantity'] /= 2.
                second = shipments.loc[index].copy()
                second.Shipment_ID += '_SPLIT'; second.Charge_ID += '_SPLIT'
                self.tables['prospective_shipments'] = pd.concat([shipments, second.to_frame().T], ignore_index=True)
                second_line = lines.loc[li].copy(); second_line.Shipment_ID = second.Shipment_ID
                self.tables['prospective_shipment_lines'] = pd.concat([lines, second_line.to_frame().T], ignore_index=True)
                self.bind_costs()
                result = self.calculate()
                self.assertEqual(result['Conditional_TLC_Status'], READY, result)

    def test_included_labour_has_one_owner_and_extra_expense_is_priced_once(self):
        scope = self.tables['prospective_cost_scope']
        expenses = self.tables['prospective_expenses']
        for hub in self.captured[SCENARIO_ID][1].Hub_ID:
            fm = scope.Scenario.eq(SCENARIO_ID) & scope.Hub_ID.eq(hub) & scope.Component.eq('FACILITY_WAREHOUSE')
            lm = scope.Scenario.eq(SCENARIO_ID) & scope.Hub_ID.eq(hub) & scope.Component.eq('LOGISTICS_LABOUR')
            scope.loc[fm, 'Cost_Items_JSON'] = json.dumps(['FACILITY_WAREHOUSE_BUNDLE', 'LOGISTICS_LABOUR_BUNDLE'])
            scope.loc[lm, 'Applicability'] = 'INCLUDED_IN_COMPONENT'
            scope.loc[lm, 'Included_In_Component'] = 'FACILITY_WAREHOUSE'
            mask = expenses.Scenario.eq(SCENARIO_ID) & expenses.Hub_ID.eq(hub) & expenses.Component.eq('LOGISTICS_LABOUR')
            expenses.loc[mask, 'Component'] = 'FACILITY_WAREHOUSE'
        om = scope.Scenario.eq(SCENARIO_ID) & scope.Hub_ID.eq('MANILA') & scope.Component.eq('OTHER_LOGISTICS')
        scope.loc[om, 'Applicability'] = 'APPLICABLE'; scope.loc[om, 'Cost_Items_JSON'] = '["TEST_IMPORT_ADMIN"]'
        extra = dict(Scenario=SCENARIO_ID, **metadata(), Component='OTHER_LOGISTICS', Hub_ID='MANILA',
            Cost_Item='TEST_IMPORT_ADMIN', Charge_ID='TEST_INCREMENTAL_ADMIN', Value=5., Unit='PHP_PER_MONTH',
            Currency='PHP', Quantity=12., Period_Start_Day=0., Period_End_Day=364.)
        self.tables['prospective_expenses'] = pd.concat([expenses, pd.DataFrame([extra])], ignore_index=True)
        self.bind_costs()
        result = self.calculate()
        self.assertEqual(result['Conditional_TLC_Status'], READY, result)
        self.assertEqual(result['Conditional_Cost_Components']['LOGISTICS_LABOUR'], 0.)
        self.assertEqual(result['Conditional_Cost_Components']['OTHER_LOGISTICS'], 60.)

    def test_fixed_horizon_and_zero_or_nonfinite_numbers_are_not_defaults(self):
        events, inventory = self.captured[SCENARIO_ID]
        invalid = inventory.copy(); invalid['Availability_Tracked_Days'] = 365.
        row = self.tables['prospective_cost_acceptance'].Scenario.eq(SCENARIO_ID)
        self.tables['prospective_cost_acceptance'].loc[row, 'Cost_Inputs_SHA256'] = cost_input_hash(
            self.tables, events, invalid, SCENARIO_ID)
        result = calculate_conditional_cost(self.tables, events, invalid, SCENARIO_ID)
        self.assertEqual(result['Conditional_Cost_Blockers'], ['PROSPECTIVE_COST_REQUIRES_364_DAY_REPORTING_PERIOD'])
        for value in [0., -1., True, float('nan')]:
            self.tables = deepcopy(self.original)
            mask = self.tables['prospective_product_values'].Scenario.eq(SCENARIO_ID)
            # Use object dtype to exercise malformed boolean input, not pandas casting.
            self.tables['prospective_product_values']['Unit_Value'] = self.tables['prospective_product_values'].Unit_Value.astype(object)
            self.tables['prospective_product_values'].loc[mask, 'Unit_Value'] = value
            self.bind_costs()
            self.assertEqual(self.calculate()['Conditional_TLC_Status'], 'NOT_READY')

    def test_hourly_labour_uses_validated_resource_hours_and_rejects_unbound_capacity(self):
        expenses = self.tables['prospective_expenses']
        mask = expenses.Scenario.eq(SCENARIO_ID) & expenses.Component.eq('LOGISTICS_LABOUR')
        expenses.loc[mask, 'Unit'] = 'PHP_PER_HOUR'
        expenses.loc[mask, 'Quantity'] = 100.
        expenses.loc[mask, 'Resource_ID'] = 'TEST_WORKER'
        self.bind_costs()
        self.assertEqual(self.calculate()['Conditional_TLC_Status'], READY)
        resources = self.tables['resource_summary']
        resources.loc[resources.Scenario.eq(SCENARIO_ID), 'Demand_Workload_SHA256'] = 'TEST_STALE_WORKLOAD'
        self.bind_costs()
        self.assertEqual(self.calculate()['Conditional_Cost_Blockers'], ['VALIDATED_WORKLOAD_BOUND_EXPENSE_RESOURCE_REQUIRED'])

    def test_designated_idle_hub_cannot_lose_facility_and_labour_costs(self):
        config = self.tables['config']
        hubs = json.loads(config.iloc[0].Receiving_Hubs_JSON)
        config.loc[0, 'Receiving_Hubs_JSON'] = json.dumps(hubs + ['DAVAO'])
        self.bind_costs()
        self.assertEqual(self.calculate()['Conditional_Cost_Blockers'], ['COMPLETE_COMPONENT_AND_HUB_SCOPE_REQUIRED'])

    def test_authenticated_api_reaches_conditional_preference_with_record_inputs(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from api.routes.simulation import router
        app = FastAPI(); app.include_router(router)
        payload = dict(tables={k: records(v) for k, v in self.tables.items()}, random_seed=73, central_random_seed=42)
        with patch.dict('os.environ', {'MEDTEK_CAPSTONE_API_TOKEN': 'TEST_ONLY_TOKEN'}):
            with TestClient(app, headers={'X-Capstone-Token': 'TEST_ONLY_TOKEN'}) as client:
                response = client.post('/api/simulation/capstone/compare', json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result['Decision_Evidence']['Conditional_Preference']['Status'], 'CONDITIONAL_SCENARIO_PREFERENCE')
        self.assertEqual(result['Conditional_Cost_Comparison']['Status'], 'CONDITIONAL_PAIRED_COSTS_READY')
        self.assertEqual(result['TLC_Status'], 'NOT_READY')

    def test_actual_weight_basis_preserves_unknown_volume_without_inventing_zero(self):
        self.tables['prospective_product_physics']['Unit_CBM']=None
        self.bind_costs()
        self.assertNotEqual(self.calculate()['Conditional_TLC_Status'],READY)
        self.tables['prospective_shipments']['Chargeable_Quantity_Basis']='ACTUAL_WEIGHT_ONLY'
        self.tables['prospective_shipments']['Volumetric_KG_Per_CBM']=None
        self.bind_costs()
        result=self.calculate()
        self.assertEqual(result['Conditional_TLC_Status'],READY,result)
        self.assertTrue(self.tables['prospective_product_physics'].Unit_CBM.isna().all())

    def test_terminal_delivery_drain_does_not_extend_financial_period(self):
        events,inventory=self.captured['CENTRALIZED']
        delivery=events[events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertGreater(delivery.Simulation_Day.max(),364)
        self.assertTrue(inventory.Availability_Tracked_Days.eq(364).all())
        self.assertAlmostEqual(delivery.Quantity.sum(),self.tables['demand'].Regional_Forecast_Qty.sum())
        result=self.calculate('CENTRALIZED')
        self.assertEqual(result['Conditional_TLC_Status'],READY,result)
        self.assertEqual(result['Conditional_Cost_Reporting_Horizon_Days'],364)
        catalog=cost_event_catalog(events)
        self.assertTrue(any(e['Receipt_Day']>364 for e in catalog))
        self.assertEqual(len([x for x in result['Conditional_Cost_Detail'] if isinstance(x['Calculation_Basis'],dict) and 'Release_Or_Order_Day' in x['Calculation_Basis']]),len(catalog))

    def test_first5_land_rule_uses_ceiling_and_never_linearizes_excess(self):
        shipments=self.tables['prospective_shipments']
        index=shipments.index[shipments.Scenario.eq(SCENARIO_ID)&shipments.Transport_Mode.eq('LAND')][0]
        shipment=shipments.loc[index]
        tariffs=self.tables['prospective_tariffs']
        ti=tariffs.index[tariffs.Scenario.eq(SCENARIO_ID)&tariffs.Tariff_ID.eq(shipment.Tariff_ID)][0]
        tariffs.loc[ti,'Rate_Unit']='FIRST_5KG_CEIL_EXCESS_KG'
        tariffs.loc[ti,'Unit_Rate']=219.
        tariffs.loc[ti,'Excess_KG_Rate_PHP']=63.
        self.bind_costs();result=self.calculate()
        self.assertEqual(result['Conditional_TLC_Status'],READY,result)
        import math
        amount=next(x['Cost_PHP'] for x in result['Conditional_Cost_Detail'] if x['Charge_ID']==shipment.Charge_ID)
        self.assertAlmostEqual(amount,219.+math.ceil(max(0.,shipment.Chargeable_Quantity-5.))*63.)
        tariffs.loc[ti,'Excess_KG_Rate_PHP']=None
        self.bind_costs()
        self.assertNotEqual(self.calculate()['Conditional_TLC_Status'],READY)

    def test_conditional_publication_archives_inputs_seeds_and_get_checks_lineage(self):
        # Real miniature calculation; source identity/catalog are TEST-ONLY mocks.
        import tempfile,os
        from pathlib import Path
        from unittest.mock import Mock
        from services.capstone_results import publish_conditional_advisory,read_conditional_advisory
        from governed.final_study import A_HASH,A_PACKAGE
        from services.staging_settings import StagingError
        pair=service.compare_capstone(self.tables,random_seed=73,central_random_seed=42)
        binding=dict(forecast_package_id=A_PACKAGE,forecast_sha256=A_HASH,scope='COSTED476',products=476,
                     accounting=dict(proposed_quantity=float(self.tables['demand'].Regional_Forecast_Qty.sum())))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'inputs').mkdir();(root/'inputs/SCENARIO_A_FORECAST.csv').write_text('TEST_FIXTURE_NOT_COMPANY')
            archived=root/'archived.json';repo=Mock();repo.put.return_value='e'*64
            def blob(data):archived.write_bytes(data);return 'f'*64
            repo.blob.side_effect=blob;repo.artifact.return_value=archived
            with patch('services.scenario_repository.ScenarioRepository',return_value=repo),patch('services.staging_settings.StagingSettings.from_env'),patch('governed.service.PACKAGE',root),patch('governed.adapter.sha',return_value=A_HASH),patch.dict(os.environ,{'MEDTEK_CONDITIONAL_ADVISORY_ID':'e'*64}):
                key=publish_conditional_advisory(self.tables,pair,binding,random_seed=73,central_random_seed=42)
                record=repo.put.call_args.args[1];repo.get.return_value=record
                self.assertEqual((record['random_seed'],record['central_random_seed']),(73,42))
                self.assertEqual(record['input_tables_artifact'],'f'*64)
                original_read_text=Path.read_text
                def guard_manifest_read(path,*args,**kwargs):
                    if path==archived:raise AssertionError('large input artifact must not be reparsed on every read')
                    return original_read_text(path,*args,**kwargs)
                with patch.object(Path,'read_text',new=guard_manifest_read):
                    self.assertEqual(read_conditional_advisory()['advisory_id'],key)
                repo.artifact.assert_called_once_with('f'*64)
                record['forecast_sha256']='old736'
                with self.assertRaises(StagingError) as error:read_conditional_advisory()
                self.assertEqual(error.exception.code,'ADVISORY_LINEAGE')

    def test_conditional_status_label_alone_cannot_supply_cost_or_pair_acceptance(self):
        from analytics.simulation.tests.test_weighted_evaluation import WeightedEvaluationTests
        from analytics.simulation.weighted_evaluation import build_weighted_evaluation
        from services.capstone_decision import conditional_preference
        fixture = WeightedEvaluationTests(); fixture.setUp()
        costs = fixture.costs.assign(Conditional_Total_Logistics_Cost=[1., 2.], Conditional_TLC_Status=READY)
        evaluated = build_weighted_evaluation(costs, fixture.kpis, scoring_rule=approved_test_rule(),
                                               cost_evidence_scope='CONDITIONAL_SCENARIO_ONLY')
        self.assertEqual(evaluated['evaluation_status'], 'NOT_READY')
        unbound = dict(evaluation_status='READY', score_difference=1., cost_evidence_scope='CONDITIONAL_SCENARIO_ONLY')
        decision = conditional_preference(unbound, 'ALIGNED_FOR_ISOLATED_EVALUATION',
            records(self.tables['decision_acceptance']), self.engine_binding,
            {'CENTRALIZED': dict(Incomplete_Orders=0), SCENARIO_ID: dict(Incomplete_Orders=0)})
        self.assertIn('VERSIONED_CONDITIONAL_INPUT_MANIFEST_REQUIRED', decision['Blockers'])


if __name__ == '__main__':
    unittest.main()
