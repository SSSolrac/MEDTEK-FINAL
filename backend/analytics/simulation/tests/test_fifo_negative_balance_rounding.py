"""Bounded FIFO negative balance rounding checks; TEST-ONLY fixtures."""
import math
from types import SimpleNamespace

import pytest

from analytics.simulation.engine import MedTekSimulation
from analytics.simulation.direct_supplier_hub_engine import _quantity, DirectHubInputError


def _run(initial, parts):
    model = object.__new__(MedTekSimulation)
    model.quantity_epsilon = 0.0
    model.customer_backorder_queue = {('P1', 'MANILA'): [
        dict(Remaining_Qty=part, Order_ID=f'O{i}', Region='NCR',
             Demand_Day=0., Primary_Hub='MANILA', Allocation_Share=1., Fallback_Flag=False)
        for i, part in enumerate(parts)]}
    model._advance_availability_clock = lambda state: None
    events, deliveries = [], []
    model._log_inventory_event = lambda **kwargs: events.append(kwargs)
    model._schedule_customer_delivery = lambda **kwargs: deliveries.append(kwargs)
    model.logger = SimpleNamespace(log=lambda **kwargs: events.append(kwargs))
    model.env = SimpleNamespace(now=70.)
    model.scenario = 'CENTRALIZED'
    state = SimpleNamespace(on_hand=initial, backorders=initial,
                            product_id='P1', hub_id='MANILA')
    model._fulfill_inventory_backorders(state=state, source='TEST_ONLY')
    return state, events, deliveries


def test_small_negative_backorders_are_zeroed_after_verified_fifo_links():
    # Compensated linked releases slightly exceed original aggregate: 1 ULP.
    original = 1.7729020777857343
    parts = [0.34993953804471534, 0.49610721852931633,
             0.5062786549140534, 0.4205766662976493]
    assert math.fsum(parts) - original == math.ulp(original)
    state, events, deliveries = _run(original, parts)
    assert state.backorders == 0.0
    assert state.on_hand == 0.0
    assert len(deliveries) == 4
    assert not any(e.get('Event_Type') == 'UNLINKED_BACKORDER_FULFILLMENT' for e in events)
    assert events[0]['state'].backorders == 0.0
    # Terminal nonnegative validation still accepts the normalized state.
    assert _quantity(state.backorders, 'ADAPTER_PHYSICAL_BACKORDERS') == 0.0


def test_real_unmatched_recovery_is_not_normalized_away():
    qty = 1.7729020777857343
    state, events, deliveries = _run(qty, [qty - 0.1])
    unlinked = [e for e in events if e.get('Event_Type') == 'UNLINKED_BACKORDER_FULFILLMENT']
    assert len(unlinked) == 1
    assert unlinked[0]['Quantity'] > 0.09
    # Genuine missing links stay visible as anonymous recovery evidence.
    assert len(deliveries) == 1


def test_negative_balance_outside_ulp_budget_cannot_be_accepted():
    with pytest.raises(DirectHubInputError):
        _quantity(-0.001, 'ADAPTER_PHYSICAL_BACKORDERS')
