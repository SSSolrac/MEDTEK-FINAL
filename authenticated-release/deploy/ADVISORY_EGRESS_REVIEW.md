# Advisory bandwidth fix — review before deployment

Status: local implementation and offline verification complete; **not deployed**.
No database records, accounts, Storage objects, source archives, or cloud settings
were changed. No data migration or deletion is part of this change.

## What changes

| Request | Previous cold-instance behavior | New behavior |
| --- | --- | --- |
| Overview advisory summary | Reads the 914-byte summary; if missing, falls back to the full archive and forecast | Reads only the verified 914-byte summary; missing/invalid/inaccessible summary returns HTTP 503 |
| Simulation, Comparison, Decision Support and detailed exports | Downloads 577,592,908 archive bytes plus 7,919,391 forecast bytes to verify their identity, then reads the archived advisory record | Reads the verified 914-byte summary, reads the same archived advisory record and artifact registration, and returns the same full response after its original checksum and lineage checks |
| Repeat requests on a warm instance | Uses process caches and checks Storage access | Shares the summary cache between both endpoints and checks the current user's Storage access with a one-byte range request before serving cached results |
| Local mounted-evidence mode | Verifies source files on disk | Unchanged verification behavior |

The small summary is an existing release artifact, not a replacement database or
a fabricated result. Its manifest binds the original archive, forecast, archived
advisory record and complete response. The existing offline builder verifies the
original source files before generating it. The detailed response still uses
`conditional_advisory_response`, the same immutable database record, the original
full-response SHA-256, and all existing fields. Its summary projection must also
agree with the verified summary.

This moves archive byte verification out of page requests and into release
preparation. It does not check the current bytes of the large Storage archive on
every cold start. The original archive remains available for audit and offline
verification. Changed research requires a newly verified release with updated
pins; it must not silently reuse an older summary.

## Verification completed locally

- 49 backend tests passed, including 12 error-status subtests: complete detailed
  response equality, cold/warm requests, shared summary access, missing objects,
  denied access, quota/server errors, timeouts, altered bytes, altered archived
  records, altered detailed response fields, summary/detail mismatch, anonymous
  access, revoked access after caching, and local source-file verification.
- The tests use synthetic records with real test checksums, an in-memory mock
  Storage transport and stubbed read-only database results. They never contact
  Supabase. Route tests use an in-memory engine to avoid a Windows libpq loader
  restriction; they do not validate a live PostgreSQL connection.
- The existing 17 browser smoke tests passed with mocked API responses. The
  extended affected-page scenario also passed: Overview, Decision Support,
  Simulation, Comparison, full JSON export equality and populated CSV export.
- The authenticated frontend production build passed.
- No frontend production code, authentication code, Storage permissions,
  forecast calculation or historical analytics code was changed.

Backend command, from `authenticated-release/backend-test` in an environment
with the runtime and pytest installed:

```text
python -m pytest tests/test_advisory_egress.py tests/test_verified_advisory_summary.py tests/test_supabase_private_evidence.py tests/test_auth_security.py -q
```

Frontend commands, from `authenticated-release/member-frontend-test` (the browser
tests expect its local development server on port 5174):

```text
npm run build
npm run dev -- --port 5174 --strictPort
npx playwright test e2e/auth-smoke.spec.ts --workers=2
```

## Required before deployment

Live feature parity is **not yet verified** because the hosted Supabase project
is restricted. Do not deploy until these checks can be completed:

1. Confirm the existing private summary object is available to an approved user's
   JWT in `medtek-research-evidence` at the `SUMMARY_OBJECT_PATH` defined in
   `scripts/verified_advisory_summary.py`. Verify its 914-byte size, original
   checksum and source bindings with `validate_summary_bytes`. Do not make the
   bucket public or use an administrator key to substitute for the user check.
2. If the summary is absent, prepare it using the existing
   `scripts/build_verified_advisory_summary.py` and the original local archive,
   forecast and advisory record. That builder verifies all pinned inputs and
   refuses to overwrite a different output. Provisioning the generated private
   object is a separate, reviewed release step; no upload was performed here.
3. Against a private candidate environment, verify the full endpoint's canonical
   response matches `SOURCE["full_response_sha256"]`, the overview matches its
   summary, all affected pages and exports work, and missing/revoked access is
   handled correctly. Confirm Storage logs show no large archive chunk requests
   on both a cold instance and repeated visits.
4. Obtain the user's approval of this change before deploying it to Vercel.

The existing Supabase restriction is not lifted by this code change. This removes
the 578 MB advisory download and its extra forecast verification download; it
does not guarantee the whole organization remains under 5 GB. Sales Forecast and
revised history still fetch their own smaller pinned datasets, and database,
response and other project traffic still count toward applicable quotas.

No data rollback is required: this patch changes read behavior only. Reverting it
would restore the costly fallback, so avoid reverting while monitoring quota use
unless the operational tradeoff has been reviewed.
