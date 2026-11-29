# MedTek local final acceptance report

Date: 2026-11-29 (Asia/Manila)

## Verdict

**Stage 9 local acceptance: PASS.** The real container stack passed live
Supabase Auth, authorization, session, logout, concurrent API, revised-history,
evidence-integrity, and canonical parity checks. This does not authorize a
public release. Production database privileges and release approvals remain
open.

## Live acceptance results

- Live session/Auth helper: **10/10 passed**. Anonymous `/api/auth/me` was
  HTTP 200 with no user; anonymous protected API was HTTP 401. Login succeeded,
  session identity matched the local UUID allowlist, protected data returned
  HTTP 200, cookie policy passed, invalid sessions were denied, an untrusted
  Origin was rejected with HTTP 403, logout returned HTTP 204 and cleared
  cookies, and protected access after logout returned HTTP 401.
- Supplemental container helper: **7/7 passed**. Twelve concurrent authenticated
  KPI requests returned HTTP 200 and each canonical KPI digest matched. The
  revised-history route returned HTTP 200 with the expected four modeled years
  and record coverage. A new login after logout succeeded and authorized a
  protected API request.
- Six endpoint parity: **6/6 passed** against unchanged handoff digests. The
  full endpoint table is in
  [`STAGE9_ACCEPTANCE_STATUS.md`](STAGE9_ACCEPTANCE_STATUS.md).
- The current replacement application Auth credential successfully
  authenticated. No password or token was saved in the report or repository.
- Restricted database connectivity through the API remained read-only and
  TLS-verified using the approved restricted role and trusted CA.

## Canonical hashes

The original Python helper canonicalizes JSON using sorted keys, compact
separators, UTF-8, `ensure_ascii=False`, and `allow_nan=False`.

| Endpoint | SHA-256 | Result |
|---|---|---|
| `/api/simulation/runs/latest` | `47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1` | PASS |
| `/api/simulation/runs/1/kpis` | `11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819` | PASS |
| `/api/simulation/runs/1/costs` | `69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5` | PASS |
| `/api/simulation/runs/1/evaluation` | `3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b` | PASS |
| `/api/simulation/runs/1/recommendation` | `8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc` | PASS |
| `/api/simulation/capstone/advisory` | `84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a` | PASS |

The intermediate browser-side mismatch used JavaScript serialization rather than
the trusted Python canonicalizer. The original expected advisory hash matched
once the trusted verification method was applied. No response, expected hash,
research result, or evidence was altered.

## Container and evidence

- Reused the healthy existing stack; idempotent startup reported
  `EXISTING_STACK_REUSED`. Web is bound only to `127.0.0.1:18081`; API has no
  host-published port.
- API image ID:
  `069700315503ed007b7f2cab9e0d075081f97ecb15eeb273a52f01da1c61933a`.
  Web image ID:
  `d2d52149415423beb481a83a34c69561eb666803518600bc273aeeb8dd13cb1f`.
- API user `10001:10001`; web user `101:101`; read-only root filesystems;
  zero effective, permitted, and bounding capabilities; `NoNewPrivs=1`.
- Database pool: three connections maximum, no overflow. Twelve-way concurrent
  protected requests passed through the container API.
- Advisory artifact: 577,592,908 bytes;
  `42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9` — PASS.
  Forecast input:
  `985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9` — PASS.
  Revised-history input:
  `13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738` — PASS.
  All were verified inside the API container and mounted read-only.
- Post-load memory samples were 186.5 MB (API) and 12–13.3 MB (web); peak
  memory was not sampled.

## Regression and browser review

- Backend targeted suite: **36 passed**.
- Frontend Playwright: **15 passed**.
- TypeScript and Vite production build: passed.
- Browser page-by-page review showed populated saved forecasts and research
  values across the available pages; session persistence after page refresh
  was observed. Regional hub reference functionality remains available and
  correctly labeled. The app no longer requests the unapproved exploratory
  decision endpoint; tests verify that and show a clear unavailable message.
- The browser-control bridge later refused further automation when it could not
  verify the active URL. That safeguard was respected; the final Auth/API
  acceptance used the trusted live helper instead. Extension-origin warnings
  were not treated as MedTek application errors.

## Production gates

- PUBLIC TEMPORARY and PUBLIC large-object routine permissions remain effective
  for the restricted role. They are accepted only for controlled local testing;
  production requires a separately reviewed owner/provider security remedy.
- Revised staging remains disabled while original signoff and official
  selection are pending.
- No global privilege changes, public deployment, paid hosting, migration,
  research rerun, research-data write, or Storage write occurred.
- Complete rollback and team instructions are documented under `deploy/`.

## Protected research baseline

The original research calculations, data, evidence, expected API hashes,
CENTRALIZED recommendation, NOT_GRANTED approval status, and regional hub
functionality were preserved.
