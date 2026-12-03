# Implemented calculation reference

This describes inspected implementation and the unchanged saved COSTED476 evidence. It does not certify operational inputs or imply experiments were rerun. Backend paths below are relative to `authenticated-release/backend-test`.

| Measure | Implemented calculation and qualifications |
|---|---|
| Forecast totals | `api/active_forecast.py`: sum original `Forecast_Qty` with Decimal by product/week; only convert at JSON boundary. Verify both artifact hashes, uniqueness, continuous Sundays and matching product/model coverage. Display three decimals. |
| History | `api/forecast_history.py`: sum authorized eligible daily mart quantities within 2025 into Sunday-start weeks. Boundary weeks are partial; absent observations remain null. Mixed base UOM, not monetary revenue; product-matched coverage unavailable. |
| MAE / RMSE | `analytics/forecasting/metrics.py`: mean(abs(actual−forecast)); sqrt(mean((actual−forecast)^2)). Saved per-product backtest errors; base units. |
| MAPE / bias | Same module: mean(abs((actual−forecast)/actual))×100 over nonzero actuals only; mean(actual−forecast), positive underforecasting. No fabricated WAPE or accuracy percentage. |
| Regional allocation | No new regional allocation activated for the full forecast. Research simulation preserves its saved region/hub allocation and documented nonstocked serving rule (`analytics/simulation/capstone_scenario.py`), consolidating split allocations to the same final hub. Do not import older 736-product allocation weights into the new 758-product UI. |
| Physical demand | Saved input-bound COSTED476 cohort: 476 products, 287,676.22221877455 mixed base units, 364-day horizon. Source full forecast has 758 products; remaining complement is not represented as simulated demand. |
| Fulfillment | `analytics/simulation/kpi.py`: immediately fulfilled customer quantity / requested customer quantity ×100, recombining logical day/product/region demand events. Later backorder fulfillment does not repair the immediate-service numerator. |
| Stockout | Logical customer demand events with shortage / all logical demand events ×100. CDO/Davao split allocations recombined. Research score uses 1e-9 quantity tolerance; 0% scored for both. Raw numerical residual diagnostics (220 and 397 events, about 0.243894% and 0.440118%) are separately identified and not substituted for the scored KPI. |
| Lead time | Mean final completion time minus original order arrival among valid in-full completed logical orders; includes backorder waiting and transit. 90,203 centralized and 90,202 decentralized completed orders; one incomplete decentralized order excluded from this mean, not from all-order OTIF denominator. |
| OTIF | On-time AND in-full logical orders / all positive-quantity logical orders ×100. 90,203 denominator each. Uses modeled delivery events, not observed customer tracking. |
| Availability | Sum of available product×hub state-days (OnHand>0) / total tracked required-policy product×hub state-days ×100. Not 100 minus stockout rate. Invalid duration records block readiness. |
| Resource utilization | Sum busy resource-capacity time / sum available resource-capacity time ×100. Research staff-capacity assumptions are modeled; raw stored run 1 lacks a defensible denominator. Unknown capacity is not assigned zero. |
| Conditional research TLC | `services/prospective_costing.py`: sum seven accepted, input-bound components below. Cost contract checks explicit applicability, no duplicate charge identity/ownership, compatible units, shipment-event coverage, period and tariff validity. Conditional readiness is distinct from strict operational TLC. |
| Transport | Saved shipment/event lines reconciled to explicit applicable tariffs, physical quantity/weight/volume and minimum charges. No generic cost-per-forecast-row substitution. Release/order inside [0,364) defines eligible work; event drain is reconciled. Supporting inbound charges do not silently satisfy strict direct freight. |
| Inventory holding | Actual inventory quantity-day area × PHP unit value × annual holding rate /365. Valuation and exclusion boundaries must be supplied; COGS itself is not TLC. |
| Facility/labour/other | Accepted period-based fixed references: weekly cost×(364/7), monthly×(364/7)×12/52, annual×(364/7)/52 where applicable. Explicit component ownership prevents double-counting. Not observed cash expenditure. |
| Weighted evaluation | `analytics/simulation/weighted_evaluation.py` and saved scenario items: sum(weight×normalized score/100); weights sum100. Scores/rules loaded from evidence, never changed to favor a scenario. |

## Saved matched comparison

| KPI | Centralized | Decentralized |
|---|---:|---:|
| Conditional research TLC (PHP) | 540,843,259.2541544 | 1,076,313,220.3141544 |
| OTIF (%) | 99.78271232664102 | 99.56764187443876 |
| Lead time (days) | 5.343413480063713 | 3.1287576647946977 |
| Immediate fulfillment (%) | 100 | 100 |
| Availability (%) | 98.1467587034814 | 98.73884303469457 |
| Scored stockout rate (%) | 0 | 0 |
| Modeled resource utilization (%) | 7.838628762541806 | 3.1774077390221116 |
| Weighted score | 73.6295869174573 | 64.47778025015957 |

Conditional cost difference is PHP535,469,961.06. This is a modeled scenario difference, not a promised operating saving. Decentralized is faster and has higher availability, but its modeled labour and other costs are materially higher.

| Conditional component (PHP) | Centralized | Decentralized |
|---|---:|---:|
| Supplier inbound | 96,345,534.5342308 | 96,345,534.5342308 |
| Customer delivery | 218,913,898.62 | 114,462,904.38 |
| Stock transfer | 0 | 0 |
| Inventory holding | 22,821,061.649923652 | 22,821,061.649923652 |
| Facility/warehouse | 1,179,018.96 | 1,827,660.24 |
| Logistics labour | 161,031,192.60 | 672,319,315.56 |
| Other logistics | 40,552,552.89 | 168,536,743.95 |

Weights: cost30, OTIF20, lead15, fulfillment15, availability10, stockout5, resource5. Fixed linear normalization clamps to 0–100. Cost lower/upper references are 0/781,052,311.0312675 PHP (lower is better); lead0/90 days; percentage indicators0/100. Resource uses a75–85% target range with outer references0/100. The decentralized conditional cost exceeds the upper reference and therefore receives zero normalized cost score. These are accepted research normalization assumptions, not proof of company operational calibration.

CENTRALIZED is the saved higher-score research preference. Strict operational recommendation remains blocked by cost completeness, capacity and normalization evidence; the owner's separate GRANTED approval does not modify those source records.
