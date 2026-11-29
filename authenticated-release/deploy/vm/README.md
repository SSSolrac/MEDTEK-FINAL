# Linux VM release template (preparation only)

This template targets a university-managed Linux VM first, or an owner-approved
low-cost Singapore VM if campus IT cannot provide one. It uses rootless Podman
Quadlets, a private application bridge, and host Caddy for HTTPS. It does not
create accounts, install packages, provision secrets, alter the firewall, or
deploy the application.

## Release layout

```text
Team browser -- HTTPS/443 --> Caddy host service
                                  |
                                  +--> 127.0.0.1:8080 Nginx web container
                                                    |
                                                    +--> medtek-services bridge --> API
                                                                                       +--> Supabase Auth over HTTPS
                                                                                       +--> Supabase PostgreSQL :5432, verify-full
```

Only Caddy binds public ports 80/443. The web image binds port 8080 on loopback
only. The API has no host-published port. The API still needs outbound network
access to the existing Supabase project; restrict VM egress to the required
Auth HTTPS and PostgreSQL endpoints at the provider firewall where supported.
Do not mark the only application network `Internal=true`, because that would
block the API's required Supabase connections.

## Before an owner-approved release

1. Obtain written campus/provider approval for the VM, data location, TLS
   domain, monthly cost, patching, backup, incident response, and team owner.
2. Install supported Podman/Quadlet and Caddy packages from their official
   repositories. Create a dedicated unprivileged service account with rootless
   Podman and lingering enabled by the administrator.
3. Build from the reviewed commit, scan both images, publish to an approved
   private registry (or transfer the OCI archives over an approved SSH
   channel), and replace both digest placeholders with immutable SHA-256 image
   digests. Never deploy a floating tag.
4. Create `/etc/medtek/api.env` with mode `0600`, owned by the service account.
   Populate only non-password runtime settings from
   `../.env.production.example`; keep the database password out of this file.
5. Create the Podman secret `medtek-pgpassword` from a protected file outside
   the repository. Confirm the secret is mounted only in the API container as
   UID/GID 10001, mode `0400`. Mount the current Supabase CA read-only at
   `/run/secrets/supabase-ca.crt`; verify its source through the current
   official project connection instructions.
6. Provision the three exact original evidence files into
   `/srv/medtek/evidence` through an owner-authorized private transfer. Keep
   the directory private to the service account, verify each exact size and
   SHA-256 from `FINAL_DEPLOYMENT_CHECKLIST.md`, and do not place files in an
   image or public bucket. The Quadlet mounts each file read-only with a
   private SELinux label. Confirm the service account's rootless UID mapping
   can read those files before startup.
7. Install `medtek-services.network` and the two reviewed Quadlet files into
   the service account's Quadlet directory. Replace example registry digests;
   validate generated units with `systemd-analyze verify` before enabling.
8. Configure the provider firewall for SSH only from administrator IP ranges,
   HTTP/HTTPS to Caddy, and no public database/API/container ports. Confirm
   only Caddy is reachable externally.
9. Configure a real domain in the Caddyfile and set `MEDTEK_DOMAIN` in the
   Caddy service environment. Caddy automatic HTTPS requires DNS to point to
   the VM and provider ingress for ports 80/443. Keep request access logs off
   so callback query values are not logged.
10. Set the existing Supabase Auth Site URL to the approved production origin
    and add only the exact root and `/reset-password` callbacks needed by the
    application, preserving other applications' entries. Set
    `MEDTEK_AUTH_ALLOWED_ORIGINS` to the exact HTTPS origin and the confirmed,
    owner-approved Auth UUIDs. Do not add broad wildcard origins.
11. Resolve the production database PUBLIC-privilege gate in
    `PRODUCTION_SECURITY_REVIEW.md`. Do not apply a global revoke as a shortcut.
12. Check hashes, CA presence, API and web health, HTTPS redirects, session
    cookies, Auth/JWKS verification, authorized and unauthorized users,
    anonymous denial, six research hashes, advisory, revised history, regional
    hubs, monitoring, and rollback before routing team traffic.

The `Caddyfile.example` HSTS directive should be enabled only after the
production domain has valid HTTPS and all intended users reach HTTPS. The
`Strict-Transport-Security` setting shown omits `includeSubDomains` to avoid
claiming every subdomain is HTTPS-ready.

## Backups, monitoring, and rollback

- Back up the host's root-only API configuration, Quadlet files, Caddy data,
  and the private evidence release set. Never back up secrets to the Git
  repository or a public artifact store. Verify backup access and perform a
  restore drill before launch.
- Alert on health failures, sustained 5xx, repeated 401/403/429, DB pool
  exhaustion, TLS verification errors, and evidence-integrity failures. Use
  aggregate metrics only; do not use email, user UUID, cookie, or token values
  as metric labels.
- Keep the last accepted API/web digest pair. To roll back, stop ingress to
  the new web image, restore both prior immutable digests, check health and
  auth, then restore ingress. Do not rerun migrations or alter research data.

This template has not been installed or validated on a production VM. Validate
Quadlet syntax and mount behavior on the selected supported Linux image before
the final deployment approval.
