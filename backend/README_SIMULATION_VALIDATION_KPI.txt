MEDTEK SIMULATION — VALIDATION + KPI LAYER

ADD / REPLACE THESE FILES UNDER backend/analytics/simulation/

  engine.py                 updated hardening checks
  runner.py                 validation + KPI output integration
  validation.py             preflight validation layer
  kpi.py                    KPI calculation/readiness layer
  tests/
      __init__.py
      test_validation.py
      test_kpi.py
      test_engine.py

WHAT IS READY NOW

Core event KPIs from the existing SimPy skeleton:
- Stockout Occurrence
- Stockout Event Rate (supporting diagnostic)
- Order Fulfillment Rate (immediate quantity fill rate)
- Product Availability (full-fill availability at demand point)

Explicitly NOT READY until later backend pieces/approved inputs exist:
- Total Logistics Cost: needs cost module + facility/holding/transport inputs
- Customer Lead Time: needs customer delivery events, not supplier replenishment lead time
- Delivery Service Level / OTIF: needs customer delivery completion + approved on-time definition
- Resource Utilization: needs a real resource capacity denominator / resource model

IMPORTANT DESIGN SAFEGUARDS

1. Same SIM_DEMAND_INPUT is used by BOTH scenarios.
2. Centralized is Manila-only.
3. Decentralized replenishment is Supplier -> location, not Manila -> satellite.
4. Historical Stock Transfer lead time is blocked as the final decentralized supplier lead-time source.
5. INTERCO/unmapped regions cannot be silently treated as geographic simulation regions.
6. Service/non-physical products are cross-checked against SIM_PRODUCT_MASTER when available.
7. s <= S is enforced.
8. Negative inventory/replenishment parameters are blocked.
9. Stockouts stay recorded even if a later replenishment fulfills the backorder.
10. Missing KPI inputs produce NOT_READY, not fake zero values.

COMMANDS — RUN FROM backend/

Validate current inputs only:

  python -m analytics.simulation.runner --validate-only

Run tests:

  python -m unittest discover -s analytics/simulation/tests -v

Run both scenarios once the validation report has no BLOCKER failures:

  python -m analytics.simulation.runner --scenario BOTH

EXPECTED OUTPUTS

data/outputs/simulation_runs/
  SIM_VALIDATION_REPORT.csv
  SIM_RUN_SUMMARY.csv
  centralized/
    SIM_EVENT_LOG.csv
    SIM_FINAL_INVENTORY_SNAPSHOT.csv
    SIM_KPI_SUMMARY.csv
    SIM_KPI_READINESS.csv
  decentralized/
    SIM_EVENT_LOG.csv
    SIM_FINAL_INVENTORY_SNAPSHOT.csv
    SIM_KPI_SUMMARY.csv
    SIM_KPI_READINESS.csv

CURRENT EXPECTED STATUS BEFORE FORECAST/CLIENT INPUTS ARE DONE

The validation-only command is expected to show BLOCKER failures such as:
- SIM_DEMAND_INPUT empty
- inventory policy not ready
- no approved decentralized Region -> Hub map
- missing direct Supplier -> location lead times

That is correct behavior. Do not replace missing values with assumptions just to make the test pass.
