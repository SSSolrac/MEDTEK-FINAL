# MedTek authenticated development handoff

This repository is the isolated Windows/WSL development copy, not the original
research source archive. Start with `AUTH_IMPLEMENTATION.md`, then use the
deployment docs under `deploy/`.
`deploy/STAGING_RECOVERY.md` explains why verified staging files remain
disabled despite their recovery.

Local Stage 9 acceptance passed on 2026-11-29. The live Auth/API checks, six
canonical research hashes, container concurrency, revised-history integration,
and cookie/logout security results are in `deploy/STAGE9_ACCEPTANCE_STATUS.md`
and `deploy/FINAL_ACCEPTANCE_REPORT.md`. This is a local acceptance checkpoint,
not approval for public deployment.

## Reproducible inputs

- Backend dependency pins: `backend-test/requirements.txt`.
- Frontend lock: `member-frontend-test/package-lock.json`; install with
  `npm ci`.
- Start and verification procedures: `AUTH_IMPLEMENTATION.md` and
  `deploy/README.md`.
- Auth/security tests and local-browser smoke suite are checked in.
- The final Stage 9 test helper is `ops/verify_stage9_container_supplemental.py`;
  it tests loopback-only container concurrency, revised history, logout denial,
  and a fresh login after logout. Passwords are requested with hidden terminal
  input and are not logged.
- The six canonical JSON hashes are embedded in
  `ops/verify_authenticated_api_parity.py`.
- Database role and policy state was already provisioned and verified in the
  existing Supabase project. Do not rerun migrations or role SQL. Read the
  sanitized scope and production gate in `deploy/PRODUCTION_SECURITY_REVIEW.md`.

## Excluded from the clean handoff archive

The package contains Git-tracked application source and docs only. It excludes
`.git`, local `.env` files, private evidence payloads, generated caches,
`node_modules`, build output, and local databases. It also omits legacy
one-time privileged DB/Storage helpers and migration/verification scripts that
are not part of the deployed app. In particular, old helpers that request a
Supabase Secret key or use a privileged PostgreSQL login with
`sslmode=require` are not approved operational tools and must not be used.
Their source remains in the isolated developer checkout for historical
reference; the current authenticated runtime uses the restricted role with
TLS `verify-full` and authorized user access to evidence.
See `deploy/HANDOFF_EXCLUSIONS.md` for the exact omitted-file list.

The advisory artifact, forecast CSV, and revised-history CSV must be supplied
separately through an owner-approved private release process, integrity-checked
against the hashes in `deploy/FINAL_DEPLOYMENT_CHECKLIST.md`, then mounted
read-only. Never add them to this archive or a frontend bundle.

## Known boundaries

- Supabase `PUBLIC` TEMP and large-object routine EXECUTE capabilities remain
  a production security gate; do not globally revoke shared grants.
- The original staging package has been recovered and hash-verified, but its
  manifest keeps signoff and official selection `PENDING` and execution
  disabled. Staging remains unavailable until that baseline is approved and
  authenticated integration acceptance passes.
- No service is publicly deployed. The production host, domain, cost owner,
  database security boundary, backup/restore owner, and final release approval
  remain open decisions.
