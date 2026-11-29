"""Actual-engine terminal adapters for isolated evaluations; no engine execution.

Capture explicit live opening states before scheduling. Replay logger.rows in
execution order, never EventLogger.to_frame()'s presentation sorting. Generated
legacy IDs identify log evidence, not freight shipments or approved suppliers.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
import copy
import math

import pandas as pd

from analytics.simulation.direct_supplier_hub_contract import _text
from analytics.simulation.direct_supplier_hub_engine import _quantity, _require
from analytics.simulation.direct_supplier_hub_readiness import (
    ORDER_BALANCE_COLUMNS, INVENTORY_BALANCE_COLUMNS, SUPPLY_BALANCE_COLUMNS,
    quantity_matches, validate_terminal_accounting, delivery_horizon_evidence,
)
from analytics.simulation.engine import MedTekSimulation, QTY_EPS


@dataclass(frozen=True)
class OpeningCapture:
    owner: object
    kernel: object
    states: dict
    workload: pd.DataFrame
    start_date: pd.Timestamp
    horizon_days: float
    rng_state: dict | None


@dataclass(frozen=True)
class EngineTerminalEvidence:
    accounting: object
    orders: pd.DataFrame
    inventory: pd.DataFrame
    supply: pd.DataFrame
    transfers: pd.DataFrame
    deliveries: pd.DataFrame
    raw_events: pd.DataFrame

    @property
    def status(self):
        return self.accounting.status

    @property
    def production_status(self):
        return 'NOT_READY'


def capture_opening(owner):
    """Capture actual initialized balances, not inferred inventory policies."""
    from analytics.simulation.direct_supplier_hub_fulfillment import DirectSupplierHubFulfillment
    if isinstance(owner, MedTekSimulation):
        _require(owner.scenario in {'CENTRALIZED', 'DECENTRALIZED'}, 'ADAPTER_SCENARIO', 'Unsupported legacy scenario.')
        kernel = owner
        workload = owner.demand.copy(deep=True)
    else:
        _require(isinstance(owner, DirectSupplierHubFulfillment), 'ADAPTER_ENGINE', 'Supply an actual supported engine object.')
        kernel = owner._kernel
        workload = owner._requirements.groupby(['Product_ID', 'Region', 'Forecast_Week'], as_index=False).Required_Qty.agg(math.fsum).rename(
            columns={'Required_Qty': 'Regional_Forecast_Qty'})
    _require(kernel.env.now == 0 and not kernel.logger.rows and not kernel.env._queue,
             'OPENING_CAPTURE_REQUIRED', 'Capture actual opening states before scheduling any events.')
    _require(kernel.backorder_allowed, 'ADAPTER_BACKORDER_POLICY', 'This adapter supports retained FIFO backorders; lost-sales accounting needs a separate contract.')
    states = {}
    for key, state in kernel.inventory.items():
        opening = _quantity(state.on_hand, 'ADAPTER_OPENING_QUANTITY')
        _require(state.on_order == 0 and state.backorders == 0, 'ADAPTER_OPENING_PIPELINE',
                 'Nonzero opening pipelines/backorders require explicit linked schedules; do not infer anonymous commitments.')
        states[key] = opening
    _require(bool(states), 'ADAPTER_OPENING_STATES', 'Explicit initialized states required.')
    return OpeningCapture(owner, kernel, states, workload, kernel.start_date, kernel.simulation_horizon_days,
                          copy.deepcopy(kernel.rng.bit_generator.state) if kernel.rng is not None else None)


def adapt_terminal(owner, opening: OpeningCapture, *, observed_day, boundary):
    """Normalize actual executed evidence at a declared boundary, without running.

    Supports full drains and already-executed prefixes. Future scheduled customer
    demand is not counted as arrived demand. Pending supplier/transfer commitments
    and undelivered physical releases remain visible. No fictional completion is
    created to obtain a complete order. Incomplete direct supply remains blocked
    by the original execution contract.
    """
    _require(owner is opening.owner, 'ADAPTER_OWNER', 'Opening capture belongs to a different engine.')
    kernel = opening.kernel
    _require(set(kernel.inventory) == set(opening.states), 'ADAPTER_STATE_SCOPE_CHANGED',
             'Initialized inventory state scope changed after capture.')
    observed = _quantity(observed_day, 'ADAPTER_OBSERVATION')
    _require(boundary in {'INCLUSIVE', 'EXCLUSIVE'}, 'ADAPTER_BOUNDARY', 'Explicit boundary required.')
    _require(kernel.env.now >= observed or math.isinf(kernel.env.peek()), 'ADAPTER_NOT_OBSERVED',
             'The engine has not executed through this observation time.')
    _require(not (boundary == 'INCLUSIVE' and kernel.env.peek() <= observed), 'ADAPTER_PENDING_BOUNDARY',
             'Unprocessed events at/before the inclusive observation prevent a complete snapshot.')
    raw = [dict(row) for row in kernel.logger.rows]
    _require(bool(raw), 'ADAPTER_EVENTS_REQUIRED', 'Actual executed events required.')
    days = [_quantity(row['Simulation_Day'], 'ADAPTER_EVENT_DAY') for row in raw]
    _require(days == sorted(days), 'ADAPTER_CHRONOLOGY', 'Raw execution order must be preserved.')
    selected = [row for row in raw if row['Simulation_Day'] < observed or
                (boundary == 'INCLUSIVE' and row['Simulation_Day'] == observed)]
    physical = {key: dict(Product_ID=key[0], Hub_ID=key[1], Opening_Qty=value,
        Supplier_Received_Qty=0., Transfer_In_Qty=0., Transfer_Out_Qty=0.,
        Customer_Released_Qty=0., Final_On_Hand=value, Final_Backorders=0.,
        Final_On_Order=0., Final_Transfer_On_Order=0.) for key, value in opening.states.items()}
    customers, queues, suppliers, transfers = {}, {}, {}, []
    release_parts, delivery_parts = {}, {}
    suppliers_by_state = {}
    seen_fulfillments = set()
    logical_by_original, original_by_logical = {}, {}
    latest_backorders = {key: 0. for key in physical}
    transfer_commitments = {key: 0. for key in physical}
    for index, row in enumerate(selected):
        event = row['Event_Type']
        key = (_text(row.get('Product_ID')), _text(row.get('Hub_ID')))
        _require(key in physical, 'ADAPTER_STATE_REFERENCE', f'Unknown event state {key}.')
        state = physical[key]
        day = row['Simulation_Day']
        original = _text(row.get('Order_ID'))
        customer_key = (original, *key)
        def qty(field='Quantity', positive=False):
            return _quantity(row.get(field), 'ADAPTER_' + field.upper(), positive=positive)
        if event == 'DEMAND_ARRIVAL':
            _require(original != '' and customer_key not in customers, 'ADAPTER_DEMAND_IDENTITY', 'Missing/duplicate demand allocation.')
            region = _text(row.get('Region'))
            week = (opening.start_date + pd.Timedelta(days=day)).strftime('%Y-%m-%d')
            logical_id = json.dumps([key[0], region, week], separators=(',', ':'))
            _require(logical_by_original.get(original, logical_id) == logical_id
                     and original_by_logical.get(logical_id, original) == original,
                     'ADAPTER_LOGICAL_IDENTITY', 'Logical orders and original engine identities must be one-to-one across split hubs.')
            logical_by_original[original] = logical_id
            original_by_logical[logical_id] = original
            customers[customer_key] = dict(Order_ID=logical_id, Original_Order_ID=original,
                Product_ID=key[0], Hub_ID=key[1], Region=region, Forecast_Week=week,
                Demand_Qty=qty(positive=True), Released_Qty=0., Delivered_Qty=0., Backorder_Qty=0., In_Transit_Qty=0.)
        elif event == 'FULFILLMENT':
            _require(customer_key in customers and customer_key not in seen_fulfillments,
                     'ADAPTER_FULFILLMENT_IDENTITY', 'Each arrival requires one immediate fulfillment record.')
            order = customers[customer_key]
            _require(quantity_matches(qty('Requested_Qty'), order['Demand_Qty']), 'ADAPTER_REQUEST_QUANTITY', 'Fulfillment request differs from arrival.')
            order['Released_Qty'] = qty('Fulfilled_Qty')
            release_parts[customer_key] = [order['Released_Qty']]
            delivery_parts[customer_key] = []
            order['Backorder_Qty'] = qty('Unfulfilled_Qty')
            state['Customer_Released_Qty'] = math.fsum([state['Customer_Released_Qty'], order['Released_Qty']])
            seen_fulfillments.add(customer_key)
            if order['Backorder_Qty'] > opening.kernel.quantity_epsilon:
                queues.setdefault(key, []).append(order)
        elif event == 'BACKORDER_FULFILLMENT':
            recovery_qty = qty(positive=True)
            remaining = recovery_qty
            state['Customer_Released_Qty'] = math.fsum([state['Customer_Released_Qty'], recovery_qty])
            # V1 preserves the exact physical allocations used to schedule
            # deliveries. Old logs retain their aggregate FIFO replay contract.
            matched = []
            if 'Customer_Release_Links_V1' in row:
                links = row['Customer_Release_Links_V1']
                _require(isinstance(links, list) and bool(links),
                         'ADAPTER_UNLINKED_RECOVERY', 'Explicit customer release links required.')
                seen_links = set()
                for link in links:
                    _require(isinstance(link, dict), 'ADAPTER_UNLINKED_RECOVERY', 'Invalid release link.')
                    linked_key = (_text(link.get('Order_ID')), *key)
                    _require(linked_key in customers and linked_key in release_parts
                             and linked_key not in seen_links,
                             'ADAPTER_UNLINKED_RECOVERY', 'Missing or duplicate customer release identity.')
                    seen_links.add(linked_key)
                    order = customers[linked_key]
                    released = _quantity(link.get('Quantity'), 'ADAPTER_RELEASE_QUANTITY', positive=True)
                    _require(released <= order['Backorder_Qty'],
                             'ADAPTER_RELEASE_OVERDEMAND', 'Release exceeds outstanding customer demand.')
                    release_parts[linked_key].append(released)
                    order['Released_Qty'] = math.fsum(release_parts[linked_key])
                    order['Backorder_Qty'] -= released
                    matched.append(released)
            else:
                for order in queues.get(key, []):
                    if remaining <= opening.kernel.quantity_epsilon:
                        break
                    if order['Backorder_Qty'] <= opening.kernel.quantity_epsilon:
                        continue
                    released = min(remaining, order['Backorder_Qty'])
                    linked_key = (order['Original_Order_ID'], *key)
                    release_parts[linked_key].append(released)
                    order['Released_Qty'] = math.fsum(release_parts[linked_key])
                    order['Backorder_Qty'] -= released
                    remaining -= released
                    matched.append(released)
            matched_qty = math.fsum(matched)
            rounding_budget = 2 * max(math.ulp(recovery_qty), math.ulp(matched_qty))
            _require(bool(matched) and abs(recovery_qty - matched_qty) <= rounding_budget,
                     'ADAPTER_UNLINKED_RECOVERY',
                     (f"FIFO_DEBUG event={index} day={day} recovered={recovery_qty:.17g} " f"matched={matched_qty:.17g} remaining={remaining:.17g} " f"budget={rounding_budget:.17g} links={len(matched)} queue_len={len(queues.get(key, []))} epsilon={opening.kernel.quantity_epsilon:.17g}"))
        elif event == 'UNLINKED_BACKORDER_FULFILLMENT':
            _require(False, 'ADAPTER_UNLINKED_RECOVERY', (f'Anonymous FIFO event={index} day={day} qty={qty():.17g} '
 f'prior_event={selected[index - 1].get("Event_Type") if index else None} '
 f'prior_qty={selected[index - 1].get("Quantity") if index else None} '
 f'last_recorded_backorders={latest_backorders[key]:.17g} '
 f'linked_queue_backorders={math.fsum(o["Backorder_Qty"] for o in queues.get(key, [])):.17g}'))
        elif event == 'DELIVERY_COMPLETED':
            _require(customer_key in customers, 'ADAPTER_DELIVERY_IDENTITY', 'Delivery has no original demand allocation.')
            _require(qty('Release_Day') <= day and qty('Demand_Day') <= qty('Release_Day'),
                     'ADAPTER_DELIVERY_TIMING', 'Invalid demand/release/completion chronology.')
            order = customers[customer_key]
            delivery_parts[customer_key].append(qty(positive=True))
            order['Delivered_Qty'] = math.fsum(delivery_parts[customer_key])
            _require(order['Delivered_Qty'] <= order['Released_Qty'],
                     'ADAPTER_DELIVERY_OVERRELEASE', 'Deliveries exceed releases at this event.')
        elif event == 'REPLENISHMENT_ORDER':
            _require(_text(row.get('Source')) == 'SUPPLIER', 'ADAPTER_SUPPLY_SOURCE', 'Unsupported replenishment source.')
            identifier = _text(row.get('Supplier_Order_ID')) or f'LEGACY_LOG_ORDER:{index}'
            _require(identifier not in suppliers, 'ADAPTER_SUPPLIER_IDENTITY', 'Duplicate supplier order.')
            suppliers[identifier] = dict(Supplier_Order_ID=identifier, Product_ID=key[0], Hub_ID=key[1],
                Ordered_Qty=qty(positive=True), Received_Qty=0., Outstanding_Qty=qty(),
                Due_Day=day + qty('Lead_Time_Days'))
            suppliers_by_state.setdefault(key, []).append(suppliers[identifier])
        elif event == 'REPLENISHMENT_RECEIPT':
            identifier = _text(row.get('Supplier_Order_ID'))
            pool = ([suppliers[identifier]] if identifier in suppliers else []) if identifier else suppliers_by_state.get(key, [])
            candidates = [order for order in pool
                if order['Outstanding_Qty'] > 0
                and (order['Product_ID'], order['Hub_ID']) == key
                and quantity_matches(order['Due_Day'], day) and quantity_matches(order['Ordered_Qty'], qty())]
            _require(len(candidates) == 1, 'ADAPTER_SUPPLIER_RECEIPT', 'Receipt must match one actual outstanding order, quantity, destination and due time.')
            order = candidates[0]
            order['Received_Qty'], order['Outstanding_Qty'] = qty(positive=True), 0.
            state['Supplier_Received_Qty'] = math.fsum([state['Supplier_Received_Qty'], qty()])
        elif event == 'INVENTORY_REVIEW':
            # Review logs the exact request immediately before on-order rises.
            transfer_commitments[key] = math.fsum([transfer_commitments[key], qty()])
        elif event == 'STOCK_TRANSFER_DISPATCH':
            destination = (key[0], _text(row.get('Primary_Hub')))
            _require(destination in physical and transfer_commitments[destination] > 0,
                     'ADAPTER_TRANSFER_REQUEST', 'Dispatch needs an actual logged transfer request and receiving state.')
            state['Transfer_Out_Qty'] = math.fsum([state['Transfer_Out_Qty'], qty(positive=True)])
            transfers.append(dict(Product_ID=key[0], Origin=key[1], Hub_ID=destination[1],
                Quantity=qty(), Dispatch_Day=day, Due_Day=day + qty('Lead_Time_Days'), Received=False))
        elif event == 'STOCK_TRANSFER_RECEIPT':
            candidates = [transfer for transfer in transfers if not transfer['Received'] and
                (transfer['Product_ID'], transfer['Hub_ID']) == key and quantity_matches(transfer['Due_Day'], day)
                and quantity_matches(transfer['Quantity'], qty())]
            _require(bool(candidates), 'ADAPTER_TRANSFER_RECEIPT', 'Receipt needs matching physical dispatch evidence.')
            candidates[0]['Received'] = True
            transfer_commitments[key] -= qty(positive=True)
            _require(transfer_commitments[key] >= 0, 'ADAPTER_TRANSFER_BALANCE', 'Transfer receipts exceed commitments.')
            state['Transfer_In_Qty'] = math.fsum([state['Transfer_In_Qty'], qty()])
        if row.get('Inventory_After') is not None and pd.notna(row.get('Inventory_After')):
            state['Final_On_Hand'] = _quantity(row['Inventory_After'], 'ADAPTER_PHYSICAL_STOCK')
        if row.get('Backorders') is not None and pd.notna(row.get('Backorders')):
            latest_backorders[key] = _quantity(row['Backorders'], 'ADAPTER_PHYSICAL_BACKORDERS')
    _require(set(customers) == seen_fulfillments, 'ADAPTER_CUSTOMER_EVENT_COMPLETENESS', 'Every arrived allocation requires its actual fulfillment record.')
    for order in customers.values():
        order['In_Transit_Qty'] = order['Released_Qty'] - order['Delivered_Qty']
        _require(order['In_Transit_Qty'] >= 0, 'ADAPTER_DELIVERY_OVERRELEASE', 'Deliveries cannot exceed physical releases.')
    orders = pd.DataFrame(customers.values(), columns=[*ORDER_BALANCE_COLUMNS, 'Original_Order_ID', 'Region', 'Forecast_Week'])
    for key, state in physical.items():
        state['Final_Backorders'] = latest_backorders[key]
        state['Final_Transfer_On_Order'] = transfer_commitments[key]
        state['Final_On_Order'] = math.fsum([transfer_commitments[key], *[
            order['Outstanding_Qty'] for order in suppliers.values() if (order['Product_ID'], order['Hub_ID']) == key]])
        if len(selected) == len(raw):
            actual = kernel.inventory[key]
            _require(all(quantity_matches(actual_, normalized) for actual_, normalized in [
                (actual.on_hand, state['Final_On_Hand']), (actual.on_order, state['Final_On_Order']),
                (actual.backorders, state['Final_Backorders'])]), 'ADAPTER_LIVE_BALANCE_MISMATCH',
                f'Normalized evidence differs from live engine state {key}.')
    for key, state in physical.items():
        in_transit = math.fsum(transfer['Quantity'] for transfer in transfers if not transfer['Received']
                              and (transfer['Product_ID'], transfer['Hub_ID']) == key)
        waiting = state['Final_Transfer_On_Order'] - in_transit
        _require(waiting >= 0, 'ADAPTER_TRANSFER_COMMITMENT', 'Physical transit cannot exceed transfer commitments.')
        state['Transfer_In_Transit_Qty'] = in_transit
        state['Transfer_Waiting_Dispatch_Qty'] = waiting
        if len(selected) == len(raw):
            actual_waiting = getattr(kernel, 'transfer_backorders', {}).get(key, 0.)
            _require(quantity_matches(waiting, actual_waiting), 'ADAPTER_TRANSFER_BACKLOG',
                     'Transfer commitments differ from actual waiting-dispatch backlog.')
    inventory = pd.DataFrame(physical.values(), columns=[*INVENTORY_BALANCE_COLUMNS,
        'Transfer_In_Transit_Qty', 'Transfer_Waiting_Dispatch_Qty'])
    supply = pd.DataFrame(suppliers.values(), columns=SUPPLY_BALANCE_COLUMNS)
    transit = math.fsum(transfer['Quantity'] for transfer in transfers if not transfer['Received'])
    accounting = validate_terminal_accounting(orders, inventory, supply,
        horizon_days=opening.horizon_days, observed_day=observed, boundary=boundary,
        opening_transfer_in_transit_qty=0., transfer_in_transit_qty=transit)
    accounting = replace(accounting, summary=dict(accounting.summary,
        Transfer_Waiting_Dispatch_Qty=math.fsum(inventory.Transfer_Waiting_Dispatch_Qty)))
    # Verify canonical logical arrivals against the frozen source scope, not
    # engine-specific order-number formats or physical allocation counts.
    source = opening.workload.copy(deep=True)
    source['Forecast_Week'] = pd.to_datetime(source.Forecast_Week, format='mixed').dt.strftime('%Y-%m-%d')
    day = (pd.to_datetime(source.Forecast_Week) - opening.start_date).dt.days
    source = source[(day <= observed) if boundary == 'INCLUSIVE' else (day < observed)]
    source = source[source.Regional_Forecast_Qty.gt(0)]
    expected = source.set_index(['Product_ID', 'Region', 'Forecast_Week']).Regional_Forecast_Qty.sort_index()
    actual = orders.groupby(['Product_ID', 'Region', 'Forecast_Week']).Demand_Qty.agg(math.fsum).sort_index()
    _require(actual.index.tolist() == expected.index.tolist() and all(quantity_matches(a, b) for a, b in zip(actual, expected)),
             'ADAPTER_FROZEN_WORKLOAD', 'Actual arrivals differ from the frozen Product/Region/Week scope.')
    selected_frame = pd.DataFrame(selected)
    deliveries = delivery_horizon_evidence(selected_frame, horizon_days=opening.horizon_days)
    return EngineTerminalEvidence(accounting, orders, inventory, supply, pd.DataFrame(transfers), deliveries, selected_frame)
