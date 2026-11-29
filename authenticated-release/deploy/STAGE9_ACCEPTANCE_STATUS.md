# Stage 9 final local acceptance — PASS — 2026-11-29

Stage 9 local acceptance passed against the existing Supabase-backed container
stack at `http://127.0.0.1:18081`. No public deployment, paid service, research
write, migration, or experiment rerun was performed. Production release gates
remain open below.

## Live authentication and authorization

The trusted helper `ops/verify_live_auth_session.py` completed **10/10** checks
through the container frontend with one live Supabase Auth session:

| Check | Result |
|---|---|
| Anonymous `/api/auth/me` | HTTP 200, no user |
| Anonymous protected API | HTTP 401, `AUTH_REQUIRED` |
| Login/session and allowlist | Pass; approved UUID matched |
| Session cookie policy | Pass; HttpOnly, Secure, SameSite=Lax, path `/` |
| Approved protected API | HTTP 200 |
| Invalid session | HTTP 401, `AUTH_REQUIRED` |
| Disallowed Origin / CSRF | HTTP 403 |
| Logout | HTTP 204; session cookies cleared |
| Protected API after logout | HTTP 401; `/api/auth/me` anonymous |

The user’s replacement Auth credential successfully authenticated. The earlier
browser-side 401 was consistent with a request that had no valid session
cookie; anonymous denial is expected. A fresh helper login returned authorized
API data. The browser’s in-memory rendered state alone was not treated as proof
of an active session.

The supplemental helper `ops/verify_stage9_container_supplemental.py` completed
**7/7** checks: cookie policy and allowlist, 12 concurrent reads, revised
history, logout denial, and a new login after logout. The new login returned
HTTP 200 and could access a protected API.

## Six canonical research endpoints

The trusted Python helper used the handoff canonicalization (`json.dumps` with
sorted keys, compact separators, UTF-8, `ensure_ascii=False`, and NaN denial).
All responses were HTTP 200 and all **6/6** digests matched the unchanged
expected hashes:

| Endpoint | Canonical SHA-256 | Result |
|---|---|---|
| `/api/simulation/runs/latest` | `47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1` | PASS |
| `/api/simulation/runs/1/kpis` | `11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819` | PASS |
| `/api/simulation/runs/1/costs` | `69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5` | PASS |
| `/api/simulation/runs/1/evaluation` | `3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b` | PASS |
| `/api/simulation/runs/1/recommendation` | `8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc` | PASS |
| `/api/simulation/capstone/advisory` | `84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a` | PASS |

The earlier DevTools hash mismatch was caused by using an ad hoc JavaScript
`JSON.stringify` canonicalizer instead of the trusted Python canonicalizer.
The trusted verifier on the live container returned the original advisory
digest, so no endpoint data or expected hash was changed.

## Container, database, and evidence

- The idempotent launcher reported `EXISTING_STACK_REUSED`. Exactly one Stage 9
  API and one Stage 9 web container are attached to `medtek-stage9-fix-net`.
  A separate older web container remains on loopback port 18080 and was left
  untouched.
- API image `localhost/medtek-api:stage9-d7f73ea`, immutable local image ID
  `069700315503ed007b7f2cab9e0d075081f97ecb15eeb273a52f01da1c61933a`;
  web image `localhost/medtek-web:stage9-final`, image ID
  `d2d52149415423beb481a83a34c69561eb666803518600bc273aeeb8dd13cb1f`.
- Both containers are healthy. The web is published only at
  `127.0.0.1:18081`; the API has no host port. API runs as `10001:10001`, web
  as `101:101`. Both have read-only root filesystems, zero effective,
  permitted, and bounding Linux capabilities, and `NoNewPrivs=1`.
- API database configuration uses the existing restricted login,
  `sslmode=verify-full`, and the trusted Supabase CA mounted as a secret.
  Authenticated read queries and 6/6 parity succeeded through the container.
- SQLAlchemy pool configuration is `pool_size=3`, `max_overflow=0`,
  `pool_timeout=30`; the API contains one Uvicorn process. Twelve simultaneous
  authenticated KPI requests returned HTTP 200 and matched the KPI digest.
- Advisory artifact: 577,592,908 bytes,
  `42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9` — PASS.
  Forecast input:
  `985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9` — PASS.
  Revised-history source:
  `13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738` — PASS.
  All three mounts are read-only; hashes were checked inside the container.
- Revised-history route returned HTTP 200 and showed the original modeled
  2021–2024 record coverage with its `MODELED_SCENARIO_NOT_OBSERVED_HISTORY`
  provenance. No months, regions, or observed history were invented.
- Post-request memory samples: API 186.5 MB after the six-endpoint parity run,
  then 177.3 MB after the concurrency/revised-history run; web 12–13.3 MB.
  These are snapshots, not measured peak memory.
- The old exploratory decision request was removed from the authenticated
  Decision Support page because it is not part of the approved saved-research
  API. Playwright tests confirm no request is made and the unavailable state is
  explicit. Anonymous direct access remains denied.

## Browser, builds, and regression results

The actual MedTek browser page rendered saved values across the accepted pages
in the prior page-by-page review; refresh preserved that browser session and
the regional hub interface remained available. The current Windows browser
bridge later refused a snapshot when it could not verify the URL, so it was not
bypassed. Final live login, logout, allowlist, cookies, CSRF, parity, and
post-logout denial were verified through the real container Auth/API flow;
frontend interaction coverage is also represented by Playwright.

- Backend security, API wrapper, revised-history, evidence-integrity, and
  scoped recovery tests: **36 passed**.
- Frontend Playwright suite: **15 passed**.
- TypeScript check and Vite production build: passed.
- The final web image was built from the updated frontend and reports healthy.
- No MedTek-origin console exception was observed in the available browser
  review; extension-origin warnings were not application errors.
- The focused backend auth suite includes a passing expired-access-token
  refresh-and-cookie-rotation test. The live helper verified session identity
  and cookies but did not wait for a natural token expiry.

## Research baseline and release gates

Research data, artifact files, expected hashes, calculations, the CENTRALIZED
recommendation, NOT_GRANTED approval status, and regional hub functionality
remain unchanged. Revised staging is disabled because its original signoff and
selection remain PENDING. Historical and forecast limitations continue to be
explicitly labeled.

The restricted role retains effective database `TEMPORARY` through PUBLIC and
PUBLIC execute rights for several large-object routines. This boundary is
accepted only for controlled local development. Production requires owner or
provider review and an approved least-privilege remedy; no global PUBLIC grant
was revoked. Hosting, billing, DNS, HTTPS, production Auth redirects, backups,
monitoring, and public deployment still require separate release approval.

No research records, Supabase Storage objects, roles, grants, RLS policies,
migrations, forecasting models, or simulation results were modified for this
acceptance.
