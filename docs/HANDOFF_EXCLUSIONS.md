# Sanitized release exclusions

The authenticated release snapshot contains only tracked source from the
accepted local checkpoint. It excludes populated environment files, Auth
configuration, private evidence payloads, CSV inputs, caches, virtual
environments, dependency folders, local databases, logs, browser profiles,
container archives, and generated artifacts.

It also omits historical administrative, migration, and privileged diagnostic
helpers that are not part of the runtime. The authoritative path-by-path
review is [`authenticated-release/deploy/HANDOFF_EXCLUSIONS.md`](../authenticated-release/deploy/HANDOFF_EXCLUSIONS.md).
The retained original delivery ZIP stays outside this repository.

Do not place private evidence into Git, Docker/OCI build contexts, PDFs,
frontend bundles, or issue trackers. Obtain the three original evidence files
through the approved private channel, verify their manifest size and SHA-256,
then mount only the required files read-only. Never substitute fabricated
data.
