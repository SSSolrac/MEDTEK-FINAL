"""Regression for FIFO anonymous-event drift. Test-only quantities."""
from __future__ import annotations

import math
from types import SimpleNamespace

from analytics.simulation.engine import MedTekSimulation


def _replay(pending):
    recovered = 1.128829821097459
    model = object.__new__(MedTekSimulation)
    model.quantity_epsilon = 0.0
    key = ('P1', 'MANILA')
    model.customer_backorder_queue = {
        key: [dict(Remaining_Qty=value, Order_ID=f'O{i}', Region='NCR',
                   Demand_Day=0.0, Primary_Hub='MANILA', Allocation_Share=1.0,
                   Fallback_Flag=False)
              for i, value in enumerate(pending)]
    }
    model._advance_availability_clock = lambda state: None
    events, deliveries = [], []
    model._log_inventory_event = lambda **fields: events.append(fields)
    model._schedule_customer_delivery = lambda **fields: deliveries.append(fields)
    model.logger = SimpleNamespace(log=lambda **fields: events.append(fields))
    model.env = SimpleNamespace(now=70.0)
    model.scenario = 'CENTRALIZED'
    state = SimpleNamespace(on_hand=recovered, backorders=recovered,
                            product_id='P1', hub_id='MANILA')
    model._fulfill_inventory_backorders(state=state, source='TEST_ONLY')
    return events, deliveries


def test_sequential_subtraction_drift_does_not_create_anonymous_recovery():
    # Recorded rounding pattern: sequential subtraction > 2 ULPs,
    # compensated customer-linked total within the original 2-ULP budget.
    linked = [0.05318322626906509, 0.03339495934254898,
              0.1464778664300213, 0.05147531577663945,
              0.8442984532791837]
    recovered = 1.128829821097459
    remainder = recovered
    for quantity in linked:
        remainder -= quantity
    budget = 2 * max(math.ulp(recovered), math.ulp(math.fsum(linked)))
    assert remainder > budget
    assert abs(recovered - math.fsum(linked)) <= budget

    events, deliveries = _replay(linked)
    assert len(deliveries) == len(linked)
    assert not any(row.get('Event_Type') == 'UNLINKED_BACKORDER_FULFILLMENT'
                   for row in events)


def test_real_missing_customer_link_still_emits_unlinked_event():
    events, deliveries = _replay([1.118829821097459])
    unlinked = [row for row in events
                if row.get('Event_Type') == 'UNLINKED_BACKORDER_FULFILLMENT']
    assert len(deliveries) == 1
    assert len(unlinked) == 1
    assert unlinked[0]['Quantity'] > 0.009
