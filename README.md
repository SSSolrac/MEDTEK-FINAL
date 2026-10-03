# MedTek Decision Support System

React, TypeScript and Vite frontend for sales forecasting and comparison of centralized and decentralized distribution.

## Local development

```sh
npm install
cp .env.example .env
npm run dev
```

Set `VITE_API_BASE_URL` to the backend base URL (for example a local Python server's `/api` path). It defaults to `/api` on the frontend origin. Restart Vite after changing environment variables. The production host must provide an SPA fallback for frontend routes and route `/api` to the backend.

**No sample business data is included.** Temporary preview access is enabled by default: enter any nonempty username/email and password to open the workspace. No authentication endpoint is called, no account is created, and no credentials are stored or transmitted. Only a tab-scoped preview-session flag is saved so refresh keeps the workspace open; Sign out removes it. Analytics still require their backend APIs and remain empty or show connection errors when unavailable.

Set `VITE_AUTH_MODE=api` and restart Vite (or rebuild) to enable the backend authentication flow below. Preview access is for frontend review, not real authentication.

## Authentication contract

All requests use `credentials: include` and expect JSON, except successful logout may return HTTP 204.

| Endpoint | Request | Response |
|---|---|---|
| `GET /auth/me` | — | `{user: {id, name, email}}`, `{user: null}`, or HTTP 401 |
| `POST /auth/login` | `{email, password}` | `{user: {id, name, email}}` and a session cookie |
| `POST /auth/signup` | `{name, email, password}` | HTTP 201/200 on completed registration; the frontend then offers login |
| `POST /auth/logout` | `{}` | HTTP 204 or JSON success; invalidate the session cookie |

Failures should return a non-2xx status and `{message: string}`. If signup requires verification or approval, extend the signup response and success screen to represent that state before enabling registration.

The backend owns password hashing, email uniqueness, account policy, session creation and authorization on **every** protected endpoint. Set session cookies `HttpOnly`, `Secure` in production, and an appropriate `SameSite` policy. Enforce CSRF protection/origin checks for cookie-authenticated mutations, including login and logout. Prefer a same-origin API proxy. If using a separate origin, explicitly allow the frontend origin and credentials in CORS; do not use a wildcard origin. Passwords and session tokens are not written to browser storage by this frontend.

In API authentication mode, routes require a server-confirmed session. An HTTP 401 from a protected data endpoint clears the in-memory session and returns the user to login. After login, the user returns to the originally requested local route. Sign-out clears the analysis workspace; failure to reach the logout endpoint is reported instead of claiming success.

## Analytics contracts

See `src/types/index.ts` for the full response types. Adapt `src/services/api.ts` to the group's actual endpoint and field names.

| Endpoint | Response |
|---|---|
| `GET /forecast-options` | `{periods: string[], products: string[], regions: string[]}` |
| `GET /forecasts?period=...&product=...&region=...` | `Forecast` or `null` |
| `GET /comparisons/latest` | Most recent completed `Comparison` for the signed-in user, or `null` |
| `POST /comparisons` | Completed `Comparison` |
| `GET /comparisons/:id/recommendation` | `Recommendation` or `null` |
| `GET /analytics` | `Historical` (including `period` and `scope` labels), or `null` |
| `GET /assumptions` | `{assumptions: Assumption[], sources: {name, status}[]}`, or `null` |

An empty catalog uses empty arrays. Only backend-provided options appear in forecast filters. No product list, weekly quantities, costs, benchmark values, inventory policies or recommendations are fabricated by the frontend.

`POST /comparisons` receives `{forecastId, settings, scenarios: ['Centralized', 'Decentralized']}`. `settings` may omit `replications` and `seed`; the backend must use validated defaults and return the effective settings. Both scenarios must use the same forecast snapshot. If runs exceed the HTTP client's 30-second timeout, adapt this service to job submission and polling. Do not return an incomplete comparison as a completed one.

Missing data is returned as `null` or empty collections; server failures use non-2xx JSON errors. Requests that return HTML (such as an unconfigured frontend `/api` fallback), invalid JSON, network errors or timeouts show errors rather than sample data. Latest saved results are loaded after login and on refresh; new runs update the shared workspace state.

## Forecasting semantics

The backend prepares weekly sales history, evaluates SARIMA and Exponential Smoothing with rolling-origin validation, selects a model per forecast-ready product, refits on full usable history and stores the forecast. The team's current workflow uses a 104-week initial training window, 13-week validation horizon and 52-week 2026 forecast. These values are displayed from backend metadata, not fixed UI values.

Filters retrieve stored forecasts; they do not retrain models. An all-products aggregate must retain product-specific selections rather than claim one winning model. Supply the actual fold count, metric values, bias unit/sign convention and calendar labels. The collapsed methodology panel shows validation metadata when a forecast is available.

## Verification

- `npm run build`: TypeScript check and production build.
- `npm test`: API-authentication browser tests (locally installed Google Chrome required).
- `npm test -- --config playwright.preview.config.ts`: Temporary preview-login browser test.
- `npm run format`: Format source files.

Tests intercept API calls with test-only responses to verify authentication, empty/error states and integration behavior. Those responses are never imported by the application or included in the production build.

## Integration readiness

`VITE_API_BASE_URL` is the preferred backend URL; the previous `VITE_API_URL` name remains supported as a fallback. Never put secrets in Vite environment variables.

KPI scenario values accept numbers (including zero), `null`, or `"NOT_READY"`. A KPI can also provide an optional `status`: `READY`, `NOT_READY`, `LOADING`, or `ERROR`. A non-ready status takes precedence over numeric values. Null displays “No data available”; unavailable values are excluded from deltas, winner selection, benchmark judgments and the cost/service plot. These rules also apply to exported KPI rows.

For example, an unavailable utilization KPI can be returned as:

```json
{"key":"utilization","label":"Resource Utilization","unit":"percent","centralized":null,"decentralized":null,"status":"NOT_READY","direction":"range","benchmark":70,"upper":90}
```

The benchmark numbers above illustrate the response shape only; supply the team's actual targets. Recommendations come from the backend and may be `null` or carry a non-ready `status` with `scenario: null`. Ready recommendations must include `scenario`, `summary`, `tradeoff` and `basis`. Charts and tables consume API collections; empty collections show empty states.

Before connecting the real server, agree on endpoint paths and JSON field names against `src/types/index.ts` and `src/services/api.ts`. This checklist alone does not establish compatibility with an unseen backend. Test fixtures remain under `tests/` and are not production data.
