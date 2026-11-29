# MedTek live page acceptance — 2026-11-29

Scope: authenticated browser review on loopback using the current frontend at
`127.0.0.1:5174` and backend at `127.0.0.1:8033`. This report records the
observed state; it does not authorize public deployment.

## Page-by-page results

| Page / feature | Status | Actual observation and limit |
|---|---|---|
| Overview | FIXED | Signed-in page showed saved 2026 forecast quantity 425,607.587, 736 products, 52 weeks, and a weekly chart. Historical sales for the selected period were explicitly unavailable; the chart was forecast-only. The stored CENTRALIZED preference remained research-only, with company approval not granted. |
| Sales Forecast | FIXED | The default page uses saved forecast records rather than pending staging. 2026 saved forecast and coverage were populated; revised staging remains separately marked pending. TypeScript, production build, and the 13-test Playwright suite passed. |
| Distribution Models | VERIFIED | Centralized and decentralized network summaries and regional-hub reference assignments rendered. Specific saved-run network configuration evidence was unavailable; the page labels that gap and does not present the reference hub map as verified run inputs. |
| Simulation | VERIFIED | Saved-run scope (476 physical products, 364 days, one replication), KPI table, cost comparison, and charts rendered. Research-only and NOT_GRANTED approval labels remained visible. |
| Scenario Comparison | VERIFIED | Weighted scores rendered: Centralized 73.630/100, Decentralized 64.478/100, gap 9.152, with seven criteria and comparison visualization. |
| Decision Support | VERIFIED | Centralized appeared as the research recommendation. Cost and lead-time trade-offs and assumptions were shown; approval remained not granted. |
| Historical Analytics | VERIFIED | Annual series and table rendered. 2021–2024 entries were labeled modeled quantities rather than observed sales; 2025 was identified as a separate historical reference. Mixed base units and source limits were disclosed. |
| Revised History | VERIFIED | Authenticated revised-scenario integration rendered the four modeled years and the separate 2025 reference, with provenance labeling. It is a feature within Historical Analytics, not a separate navigation item. |
| Data & Assumptions | VERIFIED | Forecast period, 364-day simulation horizon, workload, methods, weekly frequency, and allocation method rendered. Unavailable final stored-run logistics inputs were identified as unavailable/review-needed instead of being inferred. |
| Data Management | VERIFIED | Historical-sales source inventory (2021–2025, five source files) rendered. Original staging source scope remains pending authenticated release acceptance; local workspace tools are local-development functions. |
| Regional hub interface | VERIFIED | The original hub reference data rendered with 15 active records across seven regions, including Mindanao allocations. It is clearly distinguished from stored-run configuration evidence and does not imply approval. |
| Capstone Advisory | VERIFIED | Advisory is embedded in the decision/research experience rather than a separate navigation page. Its authenticated endpoint returned HTTP 200 and matched its expected canonical hash. |
| Revised staging | UNAVAILABLE BY DESIGN | Original package signoff and official selection remain PENDING and execution is disabled. The system shows pending/unavailable state and does not fabricate staged forecasts. |

## Authenticated browser and request behavior

The browser session was authenticated. On reload, `/api/auth/me` returned HTTP
200 and protected page/API requests succeeded. After the application password
recovery, the final container acceptance performed a fresh live Auth login,
allowlist check, logout, post-logout denial, and a new login; the trusted session
helper passed 10/10 and its supplemental container helper passed 7/7. Passwords
and tokens were not recorded.

Observed browser requests returned HTTP 200 for `/api/auth/me`,
`/api/forecast-options`, `/api/forecasts`, `/api/analytics`,
`/api/simulation/capstone/advisory`, and the five saved simulation endpoints.
No MedTek console exception was observed. Extension-origin messages and the
React DevTools informational notice were not application errors. After the
final web image replacement, Decision Support rendered saved values. The
updated page no longer requests the excluded exploratory-decision route.

## Six canonical research endpoint checks

Using the final authenticated container acceptance helper, each endpoint
returned HTTP 200 and matched the canonical JSON SHA-256 recorded in the
handoff:

| Endpoint | SHA-256 | Result |
|---|---|---|
| `/api/simulation/runs/latest` | `47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1` | PASS |
| `/api/simulation/runs/1/kpis` | `11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819` | PASS |
| `/api/simulation/runs/1/costs` | `69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5` | PASS |
| `/api/simulation/runs/1/evaluation` | `3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b` | PASS |
| `/api/simulation/runs/1/recommendation` | `8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc` | PASS |
| `/api/simulation/capstone/advisory` | `84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a` | PASS |

Overall: **6/6 passed**. No expected hash or research data was changed.

## Connection and session load

- Restricted DB login succeeded after password rotation. Backend startup
  verified `sslmode=verify-full`, trusted CA, hostname verification, role
  identity, read-only transaction enforcement, 15/15 allowlisted relation
  SELECT scope, zero relation write privileges, and 15/15 RLS-enabled scoped
  relations.
- Application SQLAlchemy pool: `pool_size=3`, `max_overflow=0`; targeted test
  passed.
- Twelve simultaneous authenticated KPI reads returned HTTP 200 in the final
  container test and all twelve matched the KPI canonical hash. The service is
  configured for `pool_size=3`, `max_overflow=0`; this does not expose direct
  server-side PostgreSQL connection telemetry.
- PUBLIC TEMPORARY and large-object routine execution remain accepted for
  controlled local development only and remain an explicit production gate.

## Tests recorded

- Targeted backend tests: 36 passed, including auth refresh, pool limits,
  protected revised-history route, and evidence integrity.
- Frontend Playwright suite: 15 passed.
- TypeScript check: passed.
- Vite production build: passed.
- Live authenticated browser canonical parity: 6/6 passed.

## Required follow-up

1. Before production, resolve or formally accept the PUBLIC temporary/large
   object privilege boundary with the project owner/provider.
2. Keep staging disabled until the original signoff, official selection, and
   authenticated acceptance are complete.
3. Complete hosting account, billing, DNS, HTTPS, backup/monitoring, and final
   public deployment approvals before any public release.

Research data, evidence, expected hashes, CENTRALIZED recommendation,
NOT_GRANTED approval status, and regional hub functionality were preserved.
