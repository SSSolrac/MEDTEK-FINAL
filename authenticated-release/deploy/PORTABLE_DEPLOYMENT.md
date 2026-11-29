# Portable deployment guide (provider-neutral)

This guide makes no hosting selection and provisions no infrastructure. Build
from a clean Git checkout; provide private runtime inputs and secrets through
the deployment platform or an approved host's secret manager. Do not build from
a developer workspace containing local credential or evidence files.

## Runtime configuration

The authenticated FastAPI image reads configuration from environment variables
and starts with `python /app/scripts/run_authenticated_api.py`. Set
`MEDTEK_API_HOST` (normally `0.0.0.0`) and `MEDTEK_API_PORT` (default `8000`).
The health check is `/healthz`; `/readyz` performs a one-row read-only database
check and reports only `ready` or `503`.

Set `SUPABASE_URL`, `SUPABASE_PROJECT_REF`, the project publishable key,
approved Auth UUIDs, exact HTTPS browser origins, and
`MEDTEK_AUTH_RECOVERY_REDIRECT_URL`. The recovery callback must be on one of
the explicitly allowed origins. Add that callback to Supabase Auth's allowed
redirect URLs when a production domain is chosen. Keep the publishable key
server-side in this implementation; never put database credentials or a
Secret/service-role key in frontend environment variables.

Set `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD_FILE`,
`PGSSLMODE=verify-full`, and `PGSSLROOTCERT`. The API rejects a non-verifying
SSL mode. Mount the password file and official CA read-only; use the platform's
secret facility rather than a literal `PGPASSWORD` in production. The SQL
Alchemy pool remains three connections with zero overflow.

Keep one active API deployment per `medtek_dss_readonly` login unless the
Supabase owner explicitly raises and re-verifies its connection limit. The
role's observed limit is five total database connections. During local
acceptance, two simultaneously running API stacks occupied all five slots and
one of twelve parallel reads failed; with the older API paused, Stage 10 passed
12/12 reads using the three-connection, zero-overflow pool. If the team later
needs multiple replicas, calculate the aggregate pool ceiling and separately
approve/review the role limit and pooler capacity first.

The private file paths are configurable through
`MEDTEK_ADVISORY_ARTIFACT_PATH`, `MEDTEK_ADVISORY_FORECAST_PATH`, and
`MEDTEK_REVISED_HISTORY_SOURCE`. Keep each input at its manifest-pinned size
and SHA-256 in `private-evidence-manifest.json`, mount read-only, and keep it
outside the frontend and container build context. Advisory identities are
checked before serving; revised-history checks size, digest, and file identity
before parsing and returns unavailable if verification fails.

## Container release process

The root `.dockerignore` removes local `.env*`, private evidence, generated
files, source-control data, and local database files from build context. Python
and frontend dependencies are pinned through `requirements.txt` and
`package-lock.json`; container base images are referenced by immutable
registry digest in the Dockerfiles. Build the API and web images with Buildah
or another OCI builder, record their resulting image digests, and run the
existing local acceptance helpers against those exact digests before release.
Keep API ingress private behind the web reverse proxy. Run as the image's
non-root UID, read-only root filesystem, dropped capabilities, and
no-new-privileges. Mount only exact evidence files and CA/password secrets.
The local Podman runner is `deploy/start_stage10_local.sh`; it checks evidence
hashes, verifies a complete healthy stack before reuse, confirms the runtime
secret modes and read-only evidence mounts, refuses partial or mismatched
resources, and binds its web port to loopback. Before creating a new API stack,
it also checks established PostgreSQL sockets and refuses to start if doing so
would leave fewer than three connections for the API pool under the restricted
role's five-connection limit. If an API container is replaced, restart the
Nginx web container afterward so its startup-resolved service address refreshes;
the local readiness proxy check detects stale upstream DNS.

For production reverse proxies, terminate HTTPS at the chosen edge, preserve
the browser Origin for CSRF checks, and set Secure cookies. Add provider-side
request-rate limits for Auth endpoints, monitoring/alerting, backups, and a
tested rollback path. Do not log request query strings or authentication
headers. Public `/readyz` is intentionally minimal; keep the backend network
private regardless.

## Optional Vercel frontend

The Vite SPA can be hosted as static output (`npm ci`, `npm run build`,
`dist`) and deep links need the SPA rewrite. A template is in
`vercel.frontend.example.json`. Copy it into the Vercel project root only after
the team chooses a domain, replace the `.invalid` API destination with the
approved HTTPS reverse-proxy origin, and confirm `/api/*` stays same-origin in
the browser. Then add that exact frontend origin and recovery callback to the
backend and Supabase Auth configuration. No Vercel account is connected here.

The current FastAPI service should remain container-hosted with persistent,
private evidence mounts. The 577,592,908-byte advisory artifact exceeds
Vercel's documented 500 MB uncompressed Python function bundle limit by itself
and exceeds its documented 500 MB `/tmp` scratch capacity; the current code
expects a verified local file. Moving the backend to Vercel Functions would
require a separately designed private remote-evidence adapter and parity,
session, and performance acceptance. Do not bundle the artifact in a function.

## Gates that remain separate

- Obtain a supported production database privilege boundary for the accepted
  PUBLIC TEMPORARY and large-object routine rights; do not globally revoke
  shared rights without owner/provider approval.
- Keep revised staging disabled until its original signoff and official
  selection are accepted.
- Choose hosting, domain, HTTPS edge, monitoring, backup, incident owner, and
  production redirect configuration with the team. Do not deploy publicly
  until security and deployment approvals pass.
