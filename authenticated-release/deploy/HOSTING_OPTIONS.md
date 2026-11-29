# MedTek hosting options (not deployed)

## Workload and measured resources

The app is a static React/Vite frontend plus FastAPI, using the existing
Supabase Auth and PostgreSQL project. Three private runtime evidence files total
about 587 MB, including the 577,592,908-byte advisory artifact. Keep them
outside images and mount only their exact paths read-only.

A sample from the running local API measured about 169 MiB RSS while idle. The
advisory handler hashes files in 4 MiB streaming blocks and reads the archive
artifact's registered byte count rather than loading the 578 MB artifact into
RAM. An authenticated endpoint peak-memory trace was not collected in this
pass. Use at least 2 GB for a managed API service; a 4 GB VM gives safer room
for the host, containers, and concurrent requests. The API also needs outbound
TLS to Auth and PostgreSQL.

## Current provider comparison

| Option | Approximate cost | Fit and limitations |
|---|---:|---|
| University-managed Linux VM | Potentially $0 to the team; confirm with IT | Preferred if IT provides a maintained VM, approved data location, domain/HTTPS edge, backups, patching, and an incident/rollback owner. It can run the reviewed rootless Podman design and exact read-only evidence mounts. Availability is unconfirmed. |
| Hetzner Singapore CPX22 VM | $30.99/month before IPv4, backups, and tax | 2 vCPU, 4 GB RAM, 80 GB NVMe; 0.5 TB included traffic in the AP region. Suitable for the evidence footprint and rootless Podman. It is self-managed: the team owns patching, firewalling, backups, monitoring, and response. Current price is in the [official plan table](https://www.hetzner.com/cloud/regular-performance/) and [price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/); IPv4 is additional. |
| Fly.io, web and API Machines | About $22.09/month from listed base examples: 512 MB web $4.39 + 2 GB API $17.55 + 1 GB volume $0.15, before APAC egress/region differences | Has [private networking](https://fly.io/networking/) and [volumes](https://fly.io/volumes/). The [compute prices](https://fly.io/pricing/) vary by region, and APAC egress is extra. This run did not validate read-only evidence mounting, filesystem ownership, or production secret lifecycle. It is a lower-cost candidate for a separate proof, not the current recommendation. |
| Render, public web proxy + private API | About $32.25/month before bandwidth/tax: $7 512 MB web + $25 2 GB API + 1 GB disk at $0.25 | Managed TLS and [private services](https://render.com/docs/private-services). Free web services have 512 MB, spin down after 15 idle minutes, may take about a minute to restart, and have no persistent disks; they are not suitable for this API/evidence path ([free-tier limits](https://render.com/docs/free)). The current [compute table](https://render.com/pricing) lists $25 for 1 CPU/2 GB, and [persistent disks](https://render.com/docs/disks) cost extra. The web proxy must be a paid web service; a free static site does not provide the containerized same-origin proxy. Read-only evidence provisioning and hardening need a proof. |
| Cloudflare Pages / Workers | Static frontend may be free; Workers have 128 MB memory on both plans | Suitable for static assets, but [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) make it a poor place to run FastAPI or buffer the artifact. A streaming edge proxy could be studied separately, but cookie, origin shielding, and egress controls have not been validated for MedTek. |

Provider prices were checked against official pages on 2026-11-29. They are
estimates, not quotes. Existing Supabase charges are excluded. No account,
instance, replica, add-on, or paid service was created.

## Recommendation

Ask university IT first for a maintained, no-cost Linux VM approved for this
research data. If unavailable, validate the Singapore Hetzner CPX22 as the most
practical low-cost fit. The new `deploy/vm/` Quadlet and Caddy templates prepare
a single-origin architecture with API private to the web proxy and private
read-only evidence mounts. Do not choose the self-managed VM without a named
owner for patching, backup/restore, firewall, incident response, and monthly
costs.

The production database boundary is a separate release gate. A broker that
holds the same restricted login can narrow the query surface but cannot remove
PUBLIC TEMP or large-object capabilities. If policy requires strict
DB-enforced read-only behavior, ask the Supabase owner/provider whether a
Read Replica is eligible and obtain the project-specific quote. Supabase
requires Pro/Team/Enterprise, AWS, at least Small compute, and PostgreSQL 15+;
replicas add compute/disk cost and lag, and do not provide Auth or Storage
([eligibility](https://supabase.com/docs/guides/platform/read-replicas/getting-started),
[usage](https://supabase.com/docs/guides/platform/manage-your-usage/read-replicas)).
Do not upgrade, purchase, or alter PUBLIC privileges without owner approval.

## Private evidence and deployment shape

- Expose only Caddy over HTTPS. Caddy proxies to a loopback-only Nginx web
  container; Nginx routes `/api/` to FastAPI over the Podman app network. No API
  port is published on the VM.
- Keep Supabase Auth on the existing project and PostgreSQL on the restricted
  verified TLS endpoint. Never expose the DB password, publishable key, or
  evidence to the browser.
- Transfer only the three original evidence files to a private release staging
  area using an owner-authorized private method. Verify exact size and
  SHA-256, then mount each file read-only. Never make the Storage bucket public
  or put evidence into an image.
- Use Podman secrets for database password and the official CA file as a
  read-only mount. Inject approved Auth UUIDs and exact production origin from
  a root-only environment file/secret manager.
- Provision only confirmed team Auth users and add their exact UUIDs to the
  backend allowlist. Use Supabase invite flow; remove a UUID when a member's
  project access ends.

See [the Linux VM template](vm/README.md),
[production checklist](FINAL_DEPLOYMENT_CHECKLIST.md), and
[security review](PRODUCTION_SECURITY_REVIEW.md). Staging remains unavailable
while its original signoff and selection are pending.
