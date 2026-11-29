# Known limitations and release gates

- Production security is not accepted while the restricted role receives
  PostgreSQL PUBLIC TEMPORARY and selected large-object routine privileges.
  Keep the current controlled local-development boundary explicit. Do not run
  global revokes or deploy publicly without owner/provider approval.
- Revised staging is disabled. Its original package is pending signoff and
  official selection; no staging values are served as approved results.
- Some historical/product coverage, stored-run cost evidence, and stored-run
  network configuration are unavailable. The UI labels missing evidence and
  does not replace it with estimates.
- Regional hub allocation is reference functionality. Its documented
  provenance must remain visible; it has not been asserted as the stored
  simulation's input.
- The accepted macOS guide is prepared but has not been executed on the
  receiving teammate's Mac. Follow its stop-and-report instructions if pinned
  dependencies or local security policy prevent setup.
- Hosting, production domain, HTTPS edge, monitoring, backup/restore ownership,
  and final release approval remain unresolved. The local image digests in the
  acceptance report are not production image digests.
- The local test environment uses a five-connection PostgreSQL role limit and
  a three-connection, zero-overflow API pool. Avoid multiple simultaneous API
  deployments until the aggregate budget is reviewed.

For detailed evidence and verification scope, see
[`FINAL_ACCEPTANCE_REPORT.md`](FINAL_ACCEPTANCE_REPORT.md) and
[`authenticated-release/deploy/PRODUCTION_SECURITY_REVIEW.md`](../authenticated-release/deploy/PRODUCTION_SECURITY_REVIEW.md).
