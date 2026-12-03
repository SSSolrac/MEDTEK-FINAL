# MedTek final local acceptance report

> Historical checkpoint report. For the current 758-product consolidation and its remaining acceptance checks, see [FINAL_SYSTEM_CORRECTION_REPORT.md](FINAL_SYSTEM_CORRECTION_REPORT.md). The earlier acceptance below does not certify the newer candidate.

**Status:** Stage 10 local acceptance passed on 2026-11-29 (Asia/Manila).
This is not public deployment approval. Use the detailed source report in
[`authenticated-release/deploy/STAGE10_ACCEPTANCE_STATUS.md`](../authenticated-release/deploy/STAGE10_ACCEPTANCE_STATUS.md).

## Authenticated research parity

All six protected endpoints returned HTTP 200 and matched the accepted
canonical JSON SHA-256 values:

| Endpoint | SHA-256 |
|---|---|
| `/api/simulation/runs/latest` | `47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1` |
| `/api/simulation/runs/1/kpis` | `11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819` |
| `/api/simulation/runs/1/costs` | `69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5` |
| `/api/simulation/runs/1/evaluation` | `3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b` |
| `/api/simulation/runs/1/recommendation` | `8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc` |
| `/api/simulation/capstone/advisory` | `84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a` |

## Acceptance summary

- Live Auth, authorization, session, cookie, CSRF-origin, logout, and
  post-logout denial checks passed. Anonymous protected access and invalid
  sessions were denied.
- Twelve concurrent KPI reads passed after the older API instance was stopped;
  the active API pool was three connections with zero overflow.
- Three private evidence inputs matched the original manifest and were mounted
  read-only. Revised-history returned its original four modeled years.
- Local Podman containers were non-root, read-only-root, capability-dropped,
  no-new-privileges; API had no published host port, web was loopback-bound.
- Backend suite: 36 passed. Frontend Playwright: 15 passed. TypeScript and
  production build passed. Evidence verifier: 3/3 passed.
- Actual browser review showed saved forecasts and research values on the
  available pages. Staging remained disabled. Regional hub functionality and
  the original recommendation and approval state were preserved.

## Remaining gates

The restricted role still receives PostgreSQL PUBLIC TEMPORARY and selected
large-object routine privileges. These are accepted only for controlled local
development. Obtain provider/owner security acceptance or an approved
production architecture before release. Staging remains disabled until its
original signoff and official selection are accepted. No public deployment,
hosting purchase, permission changes, migrations, research reruns, or data
writes occurred.
