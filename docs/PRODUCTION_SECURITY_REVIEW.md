# Production security review — release gate

The authenticated local runtime uses a restricted login, TLS
`sslmode=verify-full`, read-only transactions, exact relation scope, RLS, and a
three-connection pool with zero overflow. The role had no parent role
memberships or table/column write grants in the accepted check.

The role nevertheless inherits database `TEMPORARY` and selected large-object
routine EXECUTE permissions through PostgreSQL `PUBLIC`. PostgreSQL has no
per-role DENY to cancel PUBLIC grants. Supabase advises retaining shared PUBLIC
database privileges and warns that revoking managed large-object grants can
break platform services. Do not run blanket or global REVOKE statements.

For controlled local development, the team accepted this narrower boundary.
It is not a strict database-enforced no-write guarantee. Application
read-only transactions provide an additional control, not a replacement for
database ACLs. Before production, an authorized owner/provider must accept a
supported isolation boundary. A Supabase Read Replica may be considered only
after current eligibility and recurring cost are verified and separately
approved; it has replication lag and does not provide Auth or Storage. A
separate fixed-query broker reduces credential exposure but does not remove
PUBLIC privileges from the role.

No production ACL changes were made. Preserve the accepted relation allowlist,
RLS policies, research data, and current project. The more complete analysis,
read-only catalog queries, and verification procedure are in
[`authenticated-release/deploy/PRODUCTION_SECURITY_REVIEW.md`](../authenticated-release/deploy/PRODUCTION_SECURITY_REVIEW.md).
