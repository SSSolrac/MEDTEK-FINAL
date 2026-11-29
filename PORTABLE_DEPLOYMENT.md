# Portable deployment and container operations

This directory describes the verified container design in
`authenticated-release/deploy/`; it does not authorize hosting or deployment.
Keep production disabled until every gate in
[`authenticated-release/deploy/FINAL_DEPLOYMENT_CHECKLIST.md`](authenticated-release/deploy/FINAL_DEPLOYMENT_CHECKLIST.md)
is accepted.

## Build and run boundaries

The release supplies API and web container definitions and Podman-compatible
local orchestration. Build from a clean checkout using reviewed lockfiles and
record immutable image digests. Never pass credentials or private research
inputs as build arguments or copy them into layers. Do not rely on unverified
old local image tags; rebuild and run the acceptance procedure against the
exact candidate image pair.

Publish only the HTTPS edge/web entry point. Keep the API on a private
container network with no host port. Run API as UID 10001 and web as UID 101,
with read-only root filesystems, dropped capabilities, and
`no-new-privileges`. Mount the CA, database secret, and exact verified private
evidence files read-only. Use a platform/Podman secret mechanism for the
database password; never place it in the image, process arguments, Git, or
logs.

The API pool is limited to three connections with zero overflow. The restricted
database login has a five-connection maximum; do not run overlapping API
instances against the same role. Use the documented health/readiness checks,
HTTPS cookie settings, exact origin list, evidence verifier, and rollback
steps in the detailed deployment guide.

## Release gates

- The database PUBLIC TEMPORARY and large-object capability is not accepted
  for production yet; follow the owner/provider review in
  `authenticated-release/deploy/PRODUCTION_SECURITY_REVIEW.md`.
- Confirm production domain, TLS, Secure cookies, allowed Auth redirects,
  approved-user UUID allowlist, monitoring, backup/restore owner, and rollback.
- Provision private evidence separately and verify its pinned hash and size;
  keep it outside Git and images.
- Keep staging disabled until original signoff/selection and authenticated
  integration pass.
- Run the final browser, session, authorization, API-hash, container, and
  evidence acceptance checklist before requesting public deployment approval.

The provider-neutral setup, secret names, container checks, health checks, and
rollback details are in
[`authenticated-release/deploy/PORTABLE_DEPLOYMENT.md`](authenticated-release/deploy/PORTABLE_DEPLOYMENT.md).
