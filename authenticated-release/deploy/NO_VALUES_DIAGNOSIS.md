# Local MedTek data visibility findings

Reviewed 2026-11-29 (Asia/Manila) against the signed-in browser at
`http://127.0.0.1:5174` and authenticated API at `http://127.0.0.1:8033`.

## Root cause and correction

The default Overview and Sales Forecast pages previously depended on the
revised staging forecast package. That package is intentionally pending, while
saved forecast records remain available through the authenticated forecast
API. The forecast-routing change in checkpoint `865aef6` points both pages to
saved forecast records and labels revised staging as pending. It does not use
staged values or change forecast calculations.

## Live browser verification

The signed-in browser now renders Overview forecast quantity `425,607.587`,
coverage of 736 products across 52 weeks, and a forecast chart. The page clearly
states that historical sales are unavailable for the displayed period and
shows forecast-only data. The stored research recommendation is shown as
CENTRALIZED preferred, research-only, with company approval not granted.

Authenticated requests observed from the browser returned HTTP 200 for
`/api/auth/me`, `/api/forecast-options`, `/api/forecasts`, `/api/analytics`,
the advisory route, and all five saved simulation routes. Requests completed
within approximately 0.4–3.8 seconds in the observed page load. The browser was
refreshed and remained authenticated. No MedTek-origin console exceptions were
observed; visible console messages were from browser extensions and the React
DevTools informational notice.

The review navigated the available application pages. Some source dependencies
remain unavailable by design and are identified in
[`LIVE_PAGE_ACCEPTANCE_2026-11-29.md`](LIVE_PAGE_ACCEPTANCE_2026-11-29.md).

## Automated verification

- Frontend TypeScript check: passed.
- Playwright: 13/13 passed, including saved forecast rendering when staging is
  unavailable, authentication UI, protected navigation, and request
  deduplication.
- Production frontend build: passed.
- Authenticated canonical research API parity: 6/6 passed in the browser;
  exact hashes are recorded in the live page acceptance report.
- Twelve concurrent same-origin authenticated KPI reads: all HTTP 200 in about
  5.8 seconds. Requests queued safely; this is not a direct measurement of
  PostgreSQL server-side concurrent connections.
- Backend SQLAlchemy pool is configured with `pool_size=3` and
  `max_overflow=0`; targeted regression test passed.

## Security and availability

- The application database role authenticated after the restricted-role
  password rotation, with TLS `verify-full`, the trusted CA, and hostname
  verification. The previous exposed database password was not tested after
  rotation.
- PUBLIC temporary-table and large-object routine privileges remain a
  production security gate. No global privilege changes were made.
- An application Auth password was exposed in chat earlier and must be treated
  as compromised. The user must rotate it through the reset-password flow;
  no new password is stored or requested in this report.
- Revised staging remains disabled pending its original signoff and selection
  acceptance. Unavailable functions are labeled rather than populated with
  invented values.

## Research baseline

No research records, calculations, simulation outputs, evidence, expected
hashes, approval metadata, or regional hub source files were changed. The
recommendation remains CENTRALIZED; company approval remains NOT_GRANTED.
