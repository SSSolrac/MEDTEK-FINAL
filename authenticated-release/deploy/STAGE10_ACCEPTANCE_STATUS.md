# MedTek Stage 10 local acceptance — PASS WITH PRODUCTION GATES — 2026-11-29

Stage 10 local container and actual-browser review passed. This is not a public
deployment approval. Supabase production privilege acceptance, hosting/account
selection, and final release approval remain open.

## Current local container stack

- `medtek-stage10-api-20261129` and `medtek-stage10-web-20261129` are both
  running and healthy. The API has no host-published port; the web binds only
  `127.0.0.1:18082`.
- API image ID `eba946f548ab2e0c00b08669ab62c16ced185d787b3cd73d89bb80fad805c46d`
  (`localhost/medtek-api@sha256:48ea720b10cd75f92bd8b677cf2232def8c748b2db930207da156bfb65de135f`).
- Web image ID `cce5adfd0d1279e7edf4ea6ef250ca9e2112db08856497b52a02d718f107fdbf`
  (`localhost/medtek-web@sha256:5d4a1aa20fc487edfcbd84b14a8ac7bebeec2060ac318fb727e8387cb1cc8eb2`).
- Both run non-root with read-only root filesystems, dropped Linux capabilities,
  `no-new-privileges`, and health checks. API limits: 3 GiB RAM, 2 CPUs, 128
  PIDs. Web limits: 512 MiB RAM, 1 CPU, 64 PIDs. API database pool: 3
  connections, zero overflow.
- Database password and trusted CA are Podman-managed secret files; the API
  container has no direct `PGPASSWORD` environment variable. The mount files
  are mode `0400`, TLS is `verify-full`, and all three private evidence inputs
  are mounted read-only. Evidence payloads are absent from the images.
- `/`, `/login`, `/api/healthz`, and `/api/readyz` returned HTTP 200.
- The Stage 9 API container `medtek-api-stage9-fix` is intentionally stopped
  and retained while Stage 10 is active. The restricted database login has a
  five-connection cap; running both API pools simultaneously previously left
  insufficient capacity for the 12-request acceptance test. The Stage 9 web
  stack may therefore return 502 until Stage 10 is stopped and the Stage 9 API
  is restarted.
- `deploy/start_stage10_local.sh` is idempotent for an exact healthy matching
  stack. It checks image, health, loopback bind, pool-relevant configuration,
  secret modes, TLS mode, evidence mounts, and proxied readiness. Before a new
  stack it checks existing PostgreSQL sockets and refuses if fewer than three
  slots remain in the restricted role's five-connection budget. Live reuse
  returned `EXISTING_STACK_REUSED` without creating duplicates.

## Live Supabase-backed acceptance

The one-session helper made an actual Auth login and returned:

- Anonymous session: HTTP 200 with no user; anonymous confidential API: HTTP
  401 `AUTH_REQUIRED`.
- Approved UUID allowlist: pass. Cookie policy: HttpOnly, Secure, SameSite=Lax,
  path `/`.
- Invalid session: HTTP 401 `AUTH_REQUIRED`; disallowed Origin: HTTP 403.
- Logout: HTTP 204 and session cookies cleared; protected access after logout
  denied. Login after logout succeeded and restored protected access.
- All six canonical research responses were HTTP 200 and matched the original
  hashes:

| Endpoint | Canonical SHA-256 | Result |
|---|---|---|
| `/api/simulation/runs/latest` | `47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1` | PASS |
| `/api/simulation/runs/1/kpis` | `11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819` | PASS |
| `/api/simulation/runs/1/costs` | `69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5` | PASS |
| `/api/simulation/runs/1/evaluation` | `3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b` | PASS |
| `/api/simulation/runs/1/recommendation` | `8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc` | PASS |
| `/api/simulation/capstone/advisory` | `84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a` | PASS |

The first 12-worker run returned 11/12 because the retained Stage 9 API was
also consuming the shared database-role connection limit. With that one API
container stopped, the separate capacity helper returned 12/12 HTTP 200 KPI
reads, each with the canonical hash, using pool size 3 and zero overflow. The
advisory endpoint returned its original canonical hash. One observed API
working-set sample during the fast advisory request was 127.7 MB against the
3 GiB container limit; this single sample is not a peak-memory benchmark.

The advisory artifact, forecast input, and revised-history scenario were
rechecked against the manifest: **3/3 size and SHA-256 matches**. Revised
history returned HTTP 200 and rendered the four original modeled years with
their provenance; no historical data was fabricated.

## Actual authenticated browser review

The existing signed-in Chrome session at `127.0.0.1:18082` navigated through
the production container pages and rendered:

| Page | Actual result |
|---|---|
| Overview | Saved forecast quantity 425,607.587; 736 products and 52 weeks. Historical sales for that forecast period are explicitly unavailable. Recommendation state is research-only. |
| Sales Forecast | Saved 2026 forecast quantity 425,607.587; 52 weeks. It identifies saved archive data and states revised staging remains pending; no staging values are used. |
| Distribution Models | Regional hub reference works. For Mindanao, Centralized is Manila 100%; Decentralized is Cagayan de Oro 51.4357% and Davao 48.5643%, each with Manila fallback. The page clearly states this reference is not verified as the stored simulation's input. |
| Simulation | Stored KPI table and charts rendered, including OTIF 99.78%/99.57%, availability 98.15%/98.74%, and logistics costs ₱540.84M/₱1,076.31M. The page says research-only and approval not granted. |
| Scenario Comparison | Stored scores rendered: Centralized 73.630/100, Decentralized 64.478/100, 9.152-point gap; weighted-criteria table and charts populated. |
| Decision Support | Centralized Recommended; research-only; company approval not granted. The visible rationale reports ₱535.47M lower modeled cost and the 2.21-day decentralized lead-time tradeoff. |
| Historical Analytics | Annual quantities populated for 2021–2024 modeled values and the separate 2025 reference (428,439.92); 2025 product count is explicitly not supplied. |
| Data & Assumptions | Stored period 2026-01-04–2026-12-27, 364 days, workload 476, SARIMA/Exponential Smoothing, weekly frequency, historical regional-share allocation. Final logistics-cost evidence is marked unavailable for this stored run. |
| Data Management | Historical sales coverage 2021–2025 across five source files, status Loaded. Revised staging remains explicitly pending and unavailable. |
| Revised History | Integrated into Historical Analytics; original four modeled years displayed and sourced from the verified scenario. It is labeled as modeled rather than observed history. |
| Capstone Advisory | No separate navigation page in this release. The protected advisory API is live, its response hash passes, and the stored recommendation is presented in Decision Support. |

The browser retained its authenticated UI while moving between pages. DevTools
showed Chrome-extension warnings and a generic blocked-`eval` CSP issue without
a source location; a clean Playwright context produced no application console
errors, page exceptions, or same-origin failed responses. Do not weaken the
CSP; extension attribution is not conclusive from that issue panel alone.

## Automated regression and release checks

- Backend focused suite: **43 passed**; two Starlette/AnyIO deprecation
  warnings from the existing test-client compatibility layer.
- Frontend Auth, protected navigation, staging-unavailable, API deduplication,
  Decision Support, and revised-history suite: **15/15 passed**.
- Production-container Playwright smoke: **1/1 passed** against
  `http://127.0.0.1:18082`; sign-in page, headers/CSP, readiness, anonymous
  API denial, SPA protected-route redirect, no same-origin failures, no app
  page errors, and no console errors.
- TypeScript check and Vite production build passed (Vite 6.4.5).
- Evidence verifier: **3/3 pass**.
- Local startup script syntax and exact-stack reuse check passed.
- `pip-audit` was not installed in the active WSL virtualenv when this final
  check was attempted. The earlier Stage 10 runtime dependency audit passed
  after upgrading dnspython to 2.9.2; no dependency audit package was added
  solely to repeat it.
- A combined Playwright command initially included the production-only smoke
  against the Vite default URL and failed its production-header assertion.
  The correct 15-test development suite and the production smoke run against
  port 18082 then both passed; the initial mis-targeted result is not a product
  failure.

## Production gates and protected baseline

- PUBLIC database TEMPORARY and large-object routine execution remain accepted
  only for controlled local development. No shared grants, roles, RLS, or
  Supabase settings were changed. Production remains blocked pending a
  supported database privilege boundary and owner review.
- Revised staging remains disabled until its original signoff and selection
  requirements pass. Network configuration for the stored historical run,
  detailed 2025 product coverage, and final stored-run logistics-cost evidence
  remain unavailable and are not fabricated.
- Research records, original evidence, all six expected hashes, calculations,
  CENTRALIZED recommendation, NOT_GRANTED approval metadata, and regional hub
  functionality are unchanged. No migrations, experiment reruns, Storage
  writes, billing, or public deployment occurred.
