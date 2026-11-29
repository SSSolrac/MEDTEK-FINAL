"""Synthetic physical allocations; no client records or approval evidence."""
import pytest
from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
from analytics.simulation.direct_supplier_hub_terminal import adapt_terminal, capture_opening
from analytics.simulation.engine import MedTekSimulation
from analytics.simulation.tests.test_engine import demand, mapping, policy
from analytics.simulation.tests import test_numerical_accounting_precision as fixtures


def run():
    return fixtures.NumericalAccountingPrecisionTests()._legacy_backorder_run()


def terminal(model, opening):
    return adapt_terminal(model, opening, observed_day=float(model.env.now), boundary='INCLUSIVE')


def recovery(model):
    return next(r for r in model.logger.rows if r['Event_Type'] == 'BACKORDER_FULFILLMENT')


def test_exact_links_match_deliveries_and_multiple_order_releases():
    model, opening = run()
    links = recovery(model)['Customer_Release_Links_V1']
    for link in links:
        completions = [r['Quantity'] for r in model.logger.rows
                       if r['Event_Type'] == 'DELIVERY_COMPLETED'
                       and r['Order_ID'] == link['Order_ID']
                       and r['Source'].startswith('BACKORDER_FULFILLMENT:')]
        assert completions == [link['Quantity']]
    result = terminal(model, opening)
    order = result.orders[result.orders.Original_Order_ID.eq(links[0]['Order_ID'])].iloc[0]
    assert order.Released_Qty == order.Delivered_Qty == 12.
    assert result.status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'


def test_legacy_aggregate_logs_keep_fifo_support():
    model, opening = run()
    recovery(model).pop('Customer_Release_Links_V1')
    assert terminal(model, opening).status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'


@pytest.mark.parametrize('mutation,code', [
    ('quantity', 'ADAPTER_UNLINKED_RECOVERY'), ('missing', 'ADAPTER_UNLINKED_RECOVERY'),
    ('duplicate', 'ADAPTER_UNLINKED_RECOVERY'), ('unknown', 'ADAPTER_UNLINKED_RECOVERY'),
    ('overdemand', 'ADAPTER_RELEASE_OVERDEMAND'), ('overdelivery', 'ADAPTER_DELIVERY_OVERRELEASE'),
    ('negative_backorders', 'ADAPTER_PHYSICAL_BACKORDERS'), ('live', 'ADAPTER_LIVE_BALANCE_MISMATCH'),
])
def test_material_corruption_still_fails(mutation, code):
    model, opening = run()
    row = recovery(model)
    if mutation == 'quantity': row['Quantity'] += .01
    elif mutation == 'missing': row['Customer_Release_Links_V1'] = []
    elif mutation == 'duplicate': row['Customer_Release_Links_V1'] *= 2
    elif mutation == 'unknown': row['Customer_Release_Links_V1'][0]['Order_ID'] = 'UNKNOWN_TEST_ORDER'
    elif mutation == 'overdemand': row['Customer_Release_Links_V1'][0]['Quantity'] += .01
    elif mutation == 'overdelivery':
        next(r for r in model.logger.rows if r['Event_Type'] == 'DELIVERY_COMPLETED')['Quantity'] += .01
    elif mutation == 'negative_backorders': row['Backorders'] = -.01
    else: model.inventory[('P1', 'MANILA')].on_hand += .01
    with pytest.raises(DirectHubInputError, match=code): terminal(model, opening)


def test_completions_can_arrive_in_reverse_release_order():
    model = MedTekSimulation(scenario='CENTRALIZED', demand=demand([dict(Product_ID='P1', Region='NCR', Forecast_Week=week,
            Regional_Forecast_Qty=12., Simulation_Eligible_Flag=True)
            for week in ['2026-01-05', '2026-03-16']]),
        inventory_policy=policy(initial=5, s=5, S=20, lead=2), hub_region_map=mapping())
    original_sample = model._sample_lead_time
    customer_samples = iter([100., 1., 1.])
    model._sample_lead_time = lambda movement, mode: (
        next(customer_samples) if movement == 'MANILA_TO_CUSTOMER'
        else original_sample(movement, mode))
    opening = capture_opening(model)
    model.run()
    deliveries = [r for r in model.logger.rows if r['Event_Type'] == 'DELIVERY_COMPLETED']
    assert len(deliveries) >= 2
    first_order = [r for r in deliveries if r['Order_ID'] == 'ORD-0000001']
    assert len(first_order) == 2
    assert first_order[0]['Release_Day'] > first_order[1]['Release_Day']
    assert terminal(model, opening).status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'


def test_split_completions_use_whole_event_list_compensated_sum():
    import math
    model, opening = run()
    rows = model.logger.rows
    index = next(i for i, r in enumerate(rows) if r['Event_Type'] == 'DELIVERY_COMPLETED'
                 and r['Source'].startswith('BACKORDER_FULFILLMENT:'))
    row = rows[index]
    parts = [.03] * 100 + [4.]
    assert math.fsum(parts) == row['Quantity'] == 7.
    iterative = 5.
    for part in parts:
        iterative = math.fsum([iterative, part])
    assert iterative > 12.  # Old repeated two-term sums falsely overdeliver.
    rows[index:index + 1] = [dict(row, Quantity=part, Fulfilled_Qty=part) for part in parts]
    assert terminal(model, opening).status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'
    rows[index]['Quantity'] += .001
    with pytest.raises(DirectHubInputError, match='ADAPTER_DELIVERY_OVERRELEASE'):
        terminal(model, opening)


def test_producer_remaining_allocation_does_not_accumulate_subtraction_drift():
    import math
    from analytics.simulation.tests.test_fifo_negative_balance_rounding import _run
    parts = [.03] * 100 + [4.]
    remaining = 7.
    for part in parts:
        remaining -= part
    assert abs(remaining) > 2 * math.ulp(7.)
    state, events, deliveries = _run(7., parts)
    assert [r['quantity'] for r in deliveries] == parts
    assert math.fsum(r['quantity'] for r in deliveries) == 7.
    assert state.on_hand == state.backorders == 0.
    assert not any(r.get('Event_Type') == 'UNLINKED_BACKORDER_FULFILLMENT' for r in events)
    assert events[0]['customer_release_links_v1'] == [
        dict(Order_ID=f'O{i}', Quantity=q) for i, q in enumerate(parts)]


def test_live_backorders_equal_independent_customer_pending_sum():
    import math
    from analytics.simulation.engine import SimulationInputError
    model = MedTekSimulation(scenario='CENTRALIZED', demand=demand(),
        inventory_policy=policy(initial=0), hub_region_map=mapping())
    state = model.inventory[('P1', 'MANILA')]
    for index in range(100):
        model._process_customer_demand(product_id='P1', region='NCR', quantity=.03,
            primary_hub='MANILA', fulfillment_hub='MANILA', allocation_share=1.,
            fallback_flag=False, order_id=f'TEST-{index}')
    queue = model.customer_backorder_queue[('P1', 'MANILA')]
    assert state.backorders == math.fsum(r['Remaining_Qty'] for r in queue) == 3.
    state.on_hand = 3.
    state.backorders += .001
    with pytest.raises(SimulationInputError, match='BACKORDER_LEDGER_MISMATCH'):
        model._fulfill_inventory_backorders(state=state, source='TEST_ONLY')
    state.backorders = 3.
    model._fulfill_inventory_backorders(state=state, source='TEST_ONLY')
    assert state.backorders == 0.
    assert ('P1', 'MANILA') not in model.customer_backorder_queue


def test_supplier_commitments_reconcile_exact_placements_and_receipts():
    from analytics.simulation.engine import SimulationInputError
    model = MedTekSimulation(scenario='CENTRALIZED', demand=demand(),
        inventory_policy=policy(initial=0), hub_region_map=mapping())
    state = model.inventory[('P1', 'MANILA')]
    parts = [.03] * 100 + [4.]
    for part in parts:
        model._change_supplier_commitments(state, part)
    for part in reversed(parts):
        model._change_supplier_commitments(state, -part)
    assert state.on_order == 0.
    with pytest.raises(SimulationInputError, match='NEGATIVE_SUPPLIER_COMMITMENT'):
        model._change_supplier_commitments(state, -.001)
    model._change_supplier_commitments(state, 5e-12)
    assert state.on_order == 5e-12
    state.on_order += .001
    with pytest.raises(SimulationInputError, match='SUPPLIER_COMMITMENT_LEDGER_MISMATCH'):
        model._change_supplier_commitments(state, 1.)


def test_frozen_decimal_strings_keep_identical_contract_workload_fingerprint():
    from analytics.simulation.direct_supplier_hub_methodology import workload_fingerprint
    source = demand()
    source['Regional_Forecast_Qty'] = '0.12345678901234567'
    model = MedTekSimulation(scenario='CENTRALIZED', demand=source,
        inventory_policy=policy(initial=0), hub_region_map=mapping())
    assert model.demand.Regional_Forecast_Qty.iloc[0].hex() == float('0.12345678901234567').hex()
    assert workload_fingerprint(model.demand) == workload_fingerprint(source)
    source['Regional_Forecast_Qty'] = '0.1234567890123457'
    assert workload_fingerprint(model.demand) != workload_fingerprint(source)
