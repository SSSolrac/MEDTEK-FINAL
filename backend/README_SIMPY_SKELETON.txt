MEDTEK SIMPY SKELETON

Place under:
backend/analytics/simulation/
  __init__.py
  engine.py
  runner.py

Expected inputs:
data/outputs/simulation_inputs/
  SIM_DEMAND_INPUT.csv
  SIM_INVENTORY_POLICY.csv
  SIM_HUB_REGION_MAP.csv

Run from backend:
python -m analytics.simulation.runner --scenario BOTH

Final scenarios:
CENTRALIZED = Supplier -> Manila -> Customer
DECENTRALIZED = Supplier -> Manila/Cebu/CDO/Davao/Iloilo/Pampanga/Cagayan -> Customer

Important safeguards:
- Same forecast workload is used for both scenarios.
- Stockouts are logged when they occur and are not erased by later replenishment.
- (s,S) replenishment uses Inventory Position = OnHand + OnOrder - Backorders.
- The engine blocks non-ready policies.
- The engine blocks Stock Transfer lead time as the final decentralized replenishment basis.
