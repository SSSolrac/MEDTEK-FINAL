# MedTek system checklist

Local review only. Live acceptance remains open.

| Priority | Area | Status | Local work | Remaining acceptance | Owner |
|---|---|---|---|---|---|
| High | Demand forecasting | PARTIAL | Demand Forecast terminology and sales-basis disclosure are in place. | Confirm actual orders, returns, stockouts and unfulfilled demand with the data owner. Record the accepted demand definition. | Data lead |
| High | Historical data | PARTIAL | Historical context now displays its source and coverage limitations. Modeled historical views identify estimates. | Verify observed and modeled periods across live screens. Check missing weeks and whether historical cohorts match forecast SKUs. | Data lead |
| High | Product categories | PENDING | No approved SKU category mapping was available locally. | Obtain the approved SKU mapping, check duplicates and unmapped SKUs, then add category filters and export fields. | Data and application leads |
| High | Units | PARTIAL | Mixed base-unit quantities are labeled. Current-view exports include the unit basis. | Validate base units and pack conversions. Prevent incompatible totals using the approved mapping and reconcile sample quantities. | Data lead |
| High | Forecast periods | DONE LOCAL | Weekly, monthly and annual views sum saved weekly quantities by week-start date. Missing values remain incomplete. | Confirm week-start grouping is acceptable for calendar reporting. Test boundary weeks with live data. | Application and data leads |
| High | Model comparison | PARTIAL | Selected and final model counts, fallback counts and per-SKU trace details are displayed and exportable. | Reconcile ES and SARIMA metrics, selection and fallback counts against approved source evidence. Verify zero-actual and bias conventions. | Forecast lead |
| High | Simulation | PENDING | Existing saved simulation behavior was preserved. | Confirm whether 30 independent replications and a normal distribution are required. Design seeded runs and retain inputs, failures and results if approved. | Simulation lead |
| High | Logistics | PENDING | Existing references remain available where configured. | Verify routes, shipment sizes, capacities, lead times, inventory rules and costs. Mark each input observed, estimated or assumed with source and units. | Logistics lead |
| High | Network comparison | PARTIAL | Diagrams show model design, available configuration source, binding status and fallback rules. | Trace actual shipment paths and regional shares for both scenarios. Confirm run binding and rationale with the simulation lead. | Simulation lead |
| Medium | Forecast traceability | PARTIAL | Source hash, approval scope, model configurations, fallback reasons and training windows can be inspected or exported. | Trace the original 329-unit example to SKU, period, region, units and source version. Record the gap if the example cannot be recovered. | Forecast lead |
| Medium | Uncertainty | PENDING | No new stochastic results were generated. | Confirm stochastic variables and distributions. Record seeds, independent replications, variability and sensitivity after approval. | Simulation lead |
| Medium | Decision Support | PARTIAL | Existing evidence gates and advisory behavior were covered by selected regression tests. | Validate recommendations against approved simulation outputs, weights and cost evidence. Keep blockers visible when evidence is missing. | Simulation lead |
| Medium | Data management | PARTIAL | Forecast provenance and simulation evidence export include source IDs, evidence groups, readiness and notes. | Verify actual source availability and record coverage. Confirm current configuration references are not presented as historical run inputs. | Data lead |
| Medium | Exports | DONE LOCAL | Current-view forecast CSV follows filters and period grouping. Model-trace CSV includes source hash and fallback details. | Check live downloads against displayed values and approved source data. Full source CSV remains a separate download. | Application lead |
| High | System testing | DONE LOCAL | Production build and 19 mocked browser tests passed. Selected backend suite passed 109 tests with 4 skips and 16 subtests. | Run live authenticated acceptance and verify skipped environment checks on a suitable host. Record test environment and results. | QA lead |
| High | Deployment | PENDING | Changes are local and uncommitted. No deployment or database migration was performed. | Review all diffs and private evidence dependencies, verify backup and rollback, obtain explicit release approval, then deploy through the authorized process. | Release owner |

## Completed local work packages

- [x] Terminology - Demand Forecast labels and sales-based limitations are visible.
- [x] Period views - Weekly, monthly and annual views reconcile saved weekly values using week-start grouping.
- [x] Model counts - Selected and final models and fallbacks are counted per SKU.
- [x] Model trace export - CSV includes model selection, final fit, fallback, training window and source hash.
- [x] Filtered view export - CSV matches the selected period view and filters, with grouping and unit basis.
- [x] Historical context notice - Available history displays source and coverage limitations.
- [x] Network evidence display - Current configuration, run binding and fallback rules are distinguished.
- [x] Source provenance display - Data Management shows forecast provenance and evidence export metadata.
- [x] Local regression checks - Build, browser checks and selected backend tests have recorded results.

See the companion handover PDF for test commands, limitations and release review.
