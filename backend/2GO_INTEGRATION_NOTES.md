# MedTek DSS — 2GO LAND Fallback Integration

## What changed

This patch integrates the prepared 2GO 2024 Land/Air weight-rate card into the simulation customer-delivery costing layer.

Cost hierarchy remains:

1. Historical customer-delivery origin + transport-mode evidence when available.
2. Prepared 2GO LAND fallback when historical LAND delivery cost is unavailable.
3. No silent zero-cost substitution.

The 2GO fallback uses the project-prepared scenario/hub/region -> rate-group map and the shipping-weight normalization table. The map is filtered by Scenario + Hub + Region to prevent duplicate Manila mappings across CENTRALIZED and DECENTRALIZED runs.

## Weight treatment

- Numeric `Shipping_Weight_KG`: event shipment weight = unit shipping weight x delivered quantity.
- `FIRST_5KG_BAND_ONLY`: charged at the first-5-kg base band, while exact shipment kg remains unknown in the audit output.
- Remaining unresolved weights: charged only at the first-5-kg base band as an explicitly provisional lower-bound cost. Exact kg is not fabricated.

Optional 2GO charges such as collection, crating, perishability, TFI, fuel surcharge, peak surcharge, BSA, and document stamp are not automatically added because approved event-level switches are not available.

## Files changed

- `analytics/simulation/costing.py`
- `analytics/simulation/runner.py`
- Added `analytics/simulation/tests/test_costing_2go.py`

The runner now loads and hashes:

- `data/outputs/simulation_inputs/SIM_2GO_RATE_REFERENCE.csv`
- `data/outputs/simulation_inputs/SIM_2GO_LAND_RATE_GROUP_MAP.csv`
- `data/model_ready/simulation/SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL.csv`

## Validation performed

Targeted 2GO tests pass:

- first-5-kg and excess-kg calculation
- VAT application
- scenario-specific map filtering / no duplicated Manila events
- numeric-weight, first-band-only, and residual provisional status handling

Full smoke runs with seed 42 completed successfully for both scenarios.

### Centralized smoke run

- Preflight: 43 / 43 PASS
- Delivery completions: 70,089
- All delivery events costed exactly once
- 2GO fallback cost: PHP 19,723,695.23
- Residual unresolved-weight 2GO cost: PHP 241,748.64
- Residual unresolved-weight events: 991
- Residual unresolved delivered quantity: 60.538858

### Decentralized smoke run

- Preflight: 43 / 43 PASS
- Delivery completions: 76,948
- All delivery events costed exactly once
- 2GO fallback cost: PHP 29,520,458.60
- Residual unresolved-weight 2GO cost: PHP 241,748.64
- Residual unresolved-weight events: 991
- Residual unresolved delivered quantity: 60.538858

## TLC status after this patch

2GO / LAND customer-delivery costing is no longer the missing-cost blocker. Final TLC correctly remains `NOT_READY` because separate required inputs are still unresolved:

- Supplier -> Manila direct transportation cost
- 64 positive-average-inventory Product x Hub states without a ready positive unit cost
- approved annual holding-cost rate
- Manila/HQ employee operating-cost baseline

The customer-transport model remains project-assumption based. The existing CLI flag
`--allow-provisional-customer-transport-cost` should only be used for final TLC after the team/adviser accepts this modeling layer.

## Test-suite note

The new 2GO tests pass. The repository also contains existing engine/KPI/validation tests that currently fail against the present code/fixtures independently of this 2GO patch; those were not modified as part of this task.
