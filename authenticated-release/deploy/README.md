# Deployment preparation (not deployed)

See [FINAL_DEPLOYMENT_CHECKLIST.md](FINAL_DEPLOYMENT_CHECKLIST.md) for the
production Auth, secret, evidence, backup, monitoring, and team acceptance
gates. See [PRODUCTION_SECURITY_REVIEW.md](PRODUCTION_SECURITY_REVIEW.md) for
the current Supabase-supported database privilege boundary.

These image and reverse-proxy files are preparation only. The backend must stay
behind an HTTPS same-origin frontend/reverse proxy. The API container should
not have a public ingress; route browser traffic to the web container and proxy
`/api/` internally to `medtek-api:8000`. Only the web service receives ingress.

## Build

Build with the retained Buildah/Podman toolchain from the `auth-dev` directory.
Use immutable release tags for an accepted release; these commands only create
local images and do not deploy them:

```sh
buildah bud --format docker -f deploy/Dockerfile.api -t localhost/medtek-api:local .
buildah bud --format docker -f deploy/Dockerfile.web -t localhost/medtek-web:local .
podman image inspect localhost/medtek-api:local
podman image inspect localhost/medtek-web:local
```

Do not install Docker to use these instructions. The API container must join a
private container network with no published host port; the web proxy is the
only service that may receive ingress. Publish the web port only on the
approved HTTPS edge or loopback during local validation.
Start the API first with the network alias `medtek-api`, then start Nginx on
the same private network. Nginx resolves that upstream at process startup and
exits if the alias is not yet available; orchestrated deployments should gate
web startup on API service creation/health. `/healthz` is liveness only and
does not prove PostgreSQL or Supabase Auth readiness.

The frontend build uses only same-origin `/api` requests. Do not pass Supabase
Secret keys, database passwords, Auth credentials, or research evidence as build
arguments. The publishable key is consumed only by the backend Auth proxy.

## Runtime configuration

Provide the variables listed in `.env.production.example` through the
platform's secret manager. Use the verified Supabase CA file at the configured
read-only path. Supply the database password as a Podman secret mounted at
`/run/secrets/pgpassword` and set `PGPASSWORD_FILE` to that path; do not put
the password in a container environment variable, image, build argument,
repository, or deployment log. For rootless Podman, create the secret from a
password file held outside the repository and mount it for the API's UID:

```sh
podman secret create medtek-pg-password /secure/path/postgres-password
podman run --secret medtek-pg-password,type=mount,target=pgpassword,uid=10001,gid=10001,mode=0400 \
  --env PGPASSWORD_FILE=/run/secrets/pgpassword ...
```

Set exact allowed HTTPS origins and owner-approved Auth UUIDs. Keep Secure
cookies enabled.

Provide only the exact integrity-verified advisory artifact and forecast CSV at
the two paths documented in the environment template, mounted read-only. Do not
mount the whole developer workspace or a broad evidence directory. The original
revised-history CSV is also verified locally at 1,160,481 bytes with SHA-256
`13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738`; it is
excluded from the API image and must be mounted read-only at
`/app/backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv`
only when enabling the authenticated revised-history route.

Configure the platform's edge TLS certificate and health checks before routing
traffic. Confirm the backend is private to the web proxy, HTTPS is preserved,
and the Auth cookie remains Secure. The Nginx file is an internal HTTP hop and
does not terminate external TLS.

## Container acceptance checklist

- API image runs as UID 10001; web image runs as UID 101. Both root filesystems
  are read-only, capabilities are dropped, and `no-new-privileges` is enabled.
- API has no published port and is reachable only over a private network.
- CA certificate and the three exact evidence files are read-only mounts. Do
  not mount a broad evidence folder or the developer workspace.
- Inject runtime secrets via the deployment secret manager, never image build
  args, image layers, frontend bundles, or checked-in environment files.
- Confirm API and web health checks pass, Nginx callback query values are not
  written into access logs, and unauthenticated confidential routes return
  401/403.
- Verify authenticated login/logout, approved-user allowlist, Secure cookie,
  CSRF/CORS, session expiry, revised-history output, and all six canonical
  hashes against the authorized live project before release.
- Original staging inputs are now available in the hash-verified release
  bundle, but that bundle records selection/signoff as `PENDING` and disables
  execution. Keep staging unavailable until its owner accepts the exact
  baseline and the authenticated integration is separately verified. Show the
  explicit pending status; do not substitute generated or estimated data.
- Record immutable API/web image IDs and retain the prior known-good pair.
  Roll back ingress and image tags only; do not touch research records or
  rerun migrations during rollback.

Initial dummy-configuration smoke tests verified container health, proxy
routing, anonymous denial, non-root UIDs (API 10001, web 101), read-only root
filesystems, dropped capabilities, `no-new-privileges`, and password-secret
mount permissions. The later live acceptance recorded at checkpoint `4970d38`
also verified restricted-role PostgreSQL authentication over TLS
`verify-full`, authenticated Supabase login/session/logout, the six protected
research hashes, revised-history, and the exact private evidence mounted
read-only. The current checkpoint directive records those live container
milestones as passed. Rebuild release images from the final handoff commit and
record their new immutable digests before deployment; the old dummy-smoke image
IDs are not release identifiers.

The verified native local services are loopback frontend `127.0.0.1:5174` and
backend `127.0.0.1:8033`. The legacy helper defaults have been aligned to those
ports. No public deployment or paid hosting resource has been created.

See [PRODUCTION_SECURITY_REVIEW.md](PRODUCTION_SECURITY_REVIEW.md) for the
unresolved PUBLIC privilege boundary and owner/provider review requirements.
See [HOSTING_OPTIONS.md](HOSTING_OPTIONS.md) for a costed, non-deployed hosting
comparison and [TEAM_ACCESS.md](TEAM_ACCESS.md) for invitation and revocation
operations. See [STAGING_RECOVERY.md](STAGING_RECOVERY.md) for the recovered
package integrity and its remaining pending-selection gate.

## Release gate

Do not deploy until local invited-user login, unauthorized-user denial,
anonymous denial on every confidential route, CSRF and CORS tests, secure cookie
behavior, logout/session-expiry tests, recovered-evidence hashes, and all six
authenticated response hashes pass. Review the accepted PUBLIC temporary and
large-object privileges for production separately. Keep the prior release
available for rollback and do not modify research data during release or rollback.

The authenticated revised-history route is included in the same API and fails
closed with HTTP 503 until the exact read-only CSV is mounted at the path above.
The staging API is not enabled in the frontend: its original runtime package
has been recovered and integrity-checked, but its selection/signoff remains
pending and authenticated integration has not been accepted. Do not create a
replacement configuration from guessed paths or data.

## Rollback procedure

Tag every accepted API and web image with an immutable release identifier and
retain the last known-good pair. If a release fails its health or auth checks,
remove ingress from the new web image, restore the prior web and API image tags,
then confirm the prior health endpoint and login/API behavior before reopening
traffic. Rollback is an image and ingress change only; do not rerun migrations
or alter research rows, evidence, or approval metadata.
