# MedTek final deployment and team acceptance checklist

Status: preparation only. No public hosting, paid add-ons, project permission
changes, migrations, or production credentials were applied by this runbook.

## Hosting layout

```text
Browser -- HTTPS --> approved edge / TLS termination --> Nginx web container
                                                       |
                                                       +-- private network --> FastAPI API container
                                                                                |
                                                                                +-- TLS verify-full --> Supabase Postgres
                                                                                +-- HTTPS -----------> Supabase Auth
```

- Publish only the web service through the approved HTTPS edge. Do not publish
  the API container port. Use a private container network for web-to-API.
- The Nginx-to-API hop is internal HTTP. The edge must terminate valid TLS,
  forward the original HTTPS scheme, and preserve same-origin `/api/` routing.
- Keep the existing Supabase project. Do not create a project, run migrations,
  or deploy until the approval gates below pass.
- Container builds completed locally with Buildah on 2026-11-29. Initial
  dummy-value smoke tests covered service health, same-origin proxying,
  anonymous denial, non-root IDs, read-only root filesystems, dropped
  capabilities, `no-new-privileges`, and read-only secret mounting. The later
  accepted live checkpoint records real Supabase TLS/database access,
  authenticated session/logout, exact private evidence mounts, revised-history,
  and all six authenticated API hashes as passed in the containerized app.
  Rebuild from the final handoff commit and record fresh image digests before a
  release; the earlier smoke-test image digests are not release artifacts.

## Supabase Auth and team access

Before production:

1. In the existing project's Auth URL configuration, set the Site URL to the
   approved production origin, for example `https://medtek.example.org/`.
2. Add only the exact production callback URLs required by the app, including
   the production root URL used by recovery and the `/reset-password` route.
   Preserve existing redirect entries used by other applications; do not
   replace the list wholesale. Keep localhost entries only if the owner still
   needs local development.
3. Review SMTP, invitation expiry, recovery expiry, and Auth rate limits in the
   existing project. Do not raise limits merely to bypass throttling.
4. Keep MedTek invite-only. An owner invites a team member through Supabase
   Auth, the member confirms the invitation, then the owner records the Auth
   user UUID in the deployment secret manager's
   `MEDTEK_AUTH_APPROVED_USER_IDS` value. This allowlist is application access
   control; project membership is not the same as an application Auth user.
5. Verify the invited member's email is confirmed and test that an unapproved
   Auth user receives 403 without a MedTek session. The UI's signup endpoint
   only returns the invitation-only instruction; it does not create an Auth
   user or authorize access.
6. Configure the exact production origin in
   `MEDTEK_AUTH_ALLOWED_ORIGINS`. Keep `MEDTEK_AUTH_COOKIE_SECURE=true`.

Do not put an Auth password or session token in environment variables, files,
browser bundles, issue logs, or deployment output. Users set their own
passwords through invitation/recovery email; the deployment does not store
them.

## Runtime environment and secrets

Populate the platform secret manager from `deploy/.env.production.example`.
Do not make a populated copy in Git. Required names:

- `SUPABASE_URL`
- `SUPABASE_PUBLISHABLE_KEY` (backend Auth proxy only; never a Secret or
  service-role key)
- `MEDTEK_AUTH_APPROVED_USER_IDS`
- `MEDTEK_AUTH_ALLOWED_ORIGINS`
- `MEDTEK_AUTH_COOKIE_SECURE=true`
- `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`
- `PGPASSWORD_FILE=/run/secrets/pgpassword`
- `PGSSLMODE=verify-full`
- `PGSSLROOTCERT=/run/secrets/supabase-ca.crt`

Mount the database password as a read-only platform/Podman secret accessible
only to API UID 10001. Mount the current official Supabase CA certificate
read-only. Do not expose the CA path or database credentials to the frontend.
The application role remains scoped to the 15 approved relations; its database
PUBLIC TEMP and large-object function capabilities are a production acceptance
gate described in `PRODUCTION_SECURITY_REVIEW.md`.

## Private research files

Provision only these exact files, individually mounted read-only into the API
container. Recompute size and SHA-256 from the release source before each
deployment; do not mount a developer workspace or broad evidence directory.

| File | Expected size | Expected SHA-256 |
|---|---:|---|
| Advisory binary artifact | 577,592,908 bytes | `42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9` |
| Forecast CSV | 7,919,391 bytes | `985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9` |
| Revised-history CSV | 1,160,481 bytes | `13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738` |

Mount the artifact at
`/app/archive-cache/sha256/42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9`,
the forecast at
`/app/backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv`,
and the revised-history CSV at
`/app/backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv`.
Use read-only mounts. Keep advisory and revised-history evidence private; do
not copy it into an image layer or frontend build.

## Container, network, and TLS controls

- API UID 10001; web UID 101. Require read-only root filesystems, all
  capabilities dropped, `no-new-privileges`, and only narrowly scoped tmpfs
  mounts needed by Nginx/application runtime.
- API has no public host port. The web container alone receives edge ingress.
- Use an internal-only web/API network; allow API egress only to the required
  Supabase HTTPS endpoints and the configured Postgres endpoint where the
  platform supports egress policy.
- Require PostgreSQL TLS `verify-full` and the current trusted CA. Fail startup
  or readiness if required environment or CA inputs are missing.
- Keep HTTPS on the external edge; use Secure, HttpOnly, SameSite=Lax session
  cookies. Set HSTS at the approved HTTPS edge after confirming all subdomains
  are HTTPS-capable.
- Restrict CORS to the exact HTTPS app origin; no wildcard origins and no
  credentialed cross-origin frontend/API setup.
- Use immutable image tags and record image digests. Scan the final images and
  frontend bundle for secrets, local `.env` files, private evidence, and
  credentials. Do not pass secrets as build args.

## Health, logging, and monitoring

- `/healthz` and the container health checks are liveness checks only. Before
  routing traffic, separately verify database TLS/authentication, Auth
  issuer/JWKS validation, required evidence mounts, and protected API access.
- Nginx access logging is disabled because email callback query/fragment data
  can include one-time credentials. Uvicorn runs with access logs disabled.
- Preserve sanitized Auth error codes and status classes only. Never log
  request bodies, passwords, cookies, JWTs, full database URLs, or provider
  error bodies.
- Alert on sustained health failures, 5xx rates, database pool exhaustion,
  repeated 401/403/429 events, and evidence-integrity failures. Aggregate
  counts only; do not put user emails or token values in metrics labels.

## Reproducible build and backups

- Frontend: `npm ci` using the committed lockfile, then typecheck and production
  build. Do not run audit fix or regenerate the lockfile during release.
- Backend: install from the reviewed pinned requirements in the API image;
  do not silently float or upgrade package versions. Record the resolved
  package inventory and image digest for each release.
- Confirm the project's current backup/PITR entitlement, retention, and latest
  successful backup in the Dashboard before deployment. Record the owner and
  recovery contact. Do not assert a restore is verified until a restore drill
  has been run in an approved non-production environment.
- No research experiment or migration is part of this deploy. Database rollback
  must not change saved research data, approval metadata, or evidence.

## Release acceptance gates

All items are required before final deployment approval:

- [ ] Owner/provider accepts or resolves the residual PUBLIC database
      privileges under `PRODUCTION_SECURITY_REVIEW.md`; do not execute global
      REVOKE statements as a workaround.
- [ ] Production Auth Site URL and allowlisted redirects are correct; existing
      applications' URLs remain intact.
- [ ] At least one confirmed and owner-approved application Auth user can log
      in; a valid but unapproved user cannot obtain a session.
- [ ] Session cookies are Secure, HttpOnly, SameSite=Lax; refresh rotation,
      expiry, CSRF origin checks, local logout, and post-logout denial pass.
- [ ] Anonymous requests and invalid/expired tokens are denied on every
      confidential route. Public liveness and anonymous `/auth/me` behave as
      documented.
- [ ] Frontend protected navigation and all existing regional-hub UI paths
      pass in the production build.
- [ ] Postgres connection uses the restricted identity and TLS `verify-full`;
      exact relation grants, RLS, read-only transaction enforcement, and
      production database boundary are verified from the deployed runtime.
- [ ] Each private artifact is mounted read-only at its exact path and matches
      its expected SHA-256; advisory and revised-history routes return the
      original data and expected canonical output.
- [ ] Six authenticated research endpoints return HTTP 200 and match the
      protected canonical SHA-256 manifest without modifying research data.
- [ ] Confirm the saved recommendation still reads CENTRALIZED and the
      company approval status remains NOT_GRANTED; do not infer approval from
      successful application access.
- [ ] API/web health, proxy routing, internal network isolation, non-root IDs,
      filesystem restrictions, secret mounts, sanitized logs, and no-secret
      image/frontend scan pass against the release images.
- [ ] Staging remains explicitly unavailable until the recovered original
      runtime package's `PENDING` selection/signoff is accepted and its
      authenticated integration is separately verified; no substitute data is
      shown.
- [ ] Backup/restore owner, monitoring contacts, immutable image digests, and
      rollback steps are recorded. Final public deployment has separate
      explicit owner approval.

## Rollback

Keep the prior known-good API/web image pair and secret-manager version. On a
failed release, remove edge ingress from the new web image, restore the prior
web and API image digests, verify liveness and the prior approved access path,
then reopen ingress. Restore the previous secret-manager version only if a
configuration change caused the regression. Do not run migrations, recreate
evidence, or modify research rows during rollback. Database privilege changes
are excluded from this procedure; any future approved ACL change requires its
own reviewed rollback plan and service-owner window.
