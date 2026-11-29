# MedTek production database security review

Status: proposal only. No production privilege changes have been executed.

## Verified local-development posture

The restricted `medtek_dss_readonly` login has `INHERIT` disabled, no direct
parent role memberships, no superuser, database creation, role creation,
replication, or `BYPASSRLS` capability, and a connection limit of five. The
backend sets every PostgreSQL transaction read-only and uses TLS
`verify-full`. The approved relation check found SELECT access to the 15
allowlisted MedTek relations, no extra reachable relations, and no table or
column write grants. RLS is enabled on all 15 relations with role-targeted
SELECT policies. This is suitable only for the specifically accepted
controlled local-development boundary, not production acceptance.

The database-level `TEMPORARY` privilege is effective through `PUBLIC`.
`PUBLIC` is PostgreSQL's pseudo-role applying to all database roles; there is
no per-role DENY that can cancel an inherited PUBLIC grant. The initial
diagnostic used `LIKE 'lo_%'`, where `_` is a wildcard, and therefore included
unrelated names such as `log` and `lower`. The source diagnostic and audit
queries now use the exact prefix predicate `left(proname, 3) = 'lo_'`. Treat
the previous overinclusive routine list as invalid; rerun the corrected
read-only catalog query before production acceptance. EXECUTE alone does not
grant write access to another owner's large object; large-object ACLs still
apply. It can expose object creation and write operations against objects the
calling identity is allowed to modify. Application `READ ONLY` transactions
are an additional guard, not a replacement for database privilege review.

## Provider-supported boundary and production remedy

Supabase's current guidance (updated November 4, 2026) says to leave
`CONNECT` and `TEMPORARY` on the `postgres` database granted to `PUBLIC`, and
states that the `lo_*` large-object function grants cannot be revoked safely
on a Supabase project. Supabase services receive these privileges through
`PUBLIC`; revoking them may break Auth, Storage, Realtime, the Data API,
Edge Functions, migrations, or other managed services. `NOINHERIT` does not
remove privileges from `PUBLIC`, and there is no per-role DENY in PostgreSQL.
Do not execute the earlier proposed project-wide REVOKEs. See Supabase's
[custom-role privilege guidance](https://supabase.com/kb/troubleshooting/custom-role-inherits-privileges-that-were-not-explicitly-granted-ddaa1c)
and PostgreSQL's [privilege model](https://www.postgresql.org/docs/current/ddl-priv.html).

The accepted application role is constrained at the relation level: the
recorded live preflight found SELECT on exactly the 15 allowlisted relations,
RLS enabled on all 15 with role-targeted SELECT policies, and no table or
column write grants. It also reported `TEMPORARY=True` and PUBLIC EXECUTE on
`lo_create`, `lo_from_bytea`, `lo_open`, and `lo_put`. This is a narrower
boundary than unrestricted database access, but it is not a database-enforced
no-write identity: PUBLIC temporary capability remains, and large-object
functions can create/write objects subject to large-object ownership ACLs.
The application sets every transaction read-only as an additional control;
that setting is not a substitute for database permissions, and a PostgreSQL
session can override `default_transaction_read_only`.

### Safest supported production alternative

Use a Supabase Read Replica as the backend's query endpoint if the project
meets the provider prerequisites and the owner approves the recurring cost.
Supabase documents replicas as read-only databases where SELECT is supported
and INSERT/UPDATE/DELETE are not. Keep Auth and Storage on the primary project
URL; Supabase states that those products do not use the replica endpoint.
Configure the backend's database host/port for the replica's dedicated or
pooler endpoint, preserve TLS `verify-full`, verify the role and 15 relation
grants on the replica, and measure replica lag before acceptance. A replica
reduces the consequence of database write capability, but does not remove
PUBLIC TEMP or PUBLIC function grants; temporary objects may still consume
session resources.

Read Replicas are currently documented for Pro, Team, and Enterprise projects,
with AWS, at least Small compute, and PostgreSQL 15+. They incur compute and
disk costs and are not included in the current approval to avoid paid hosting.
The previously supplied Dashboard screenshot showed a FREE plan badge, but the
current plan, region, and PostgreSQL-version eligibility could not be
reverified because the authenticated Dashboard tab is unavailable to this
session. Treat a replica as unavailable unless the owner confirms eligibility
and separately approves the recurring cost. See [Read Replicas](https://supabase.com/docs/guides/platform/read-replicas)
and [replica prerequisites](https://supabase.com/docs/guides/platform/read-replicas/getting-started).

If no replica is eligible or approved, the only no-project-change option is
the explicitly narrower controlled-backend boundary: keep the DB credential
server-side, restrict network ingress/egress, preserve fixed parameterized
queries and transaction read-only enforcement, retain the 15-relation grants,
and document acceptance of temporary-object and large-object capability.
This does not eliminate the residual database risk and should not be described
as fully write-incapable. A separate broker using the same primary role also
reduces credential exposure but does not remove the role's PUBLIC privileges.

### Impact, change controls, and rollback

- **No privilege-remediation SQL is recommended for the primary database.**
  Supabase advises retaining the PUBLIC database grants and says the managed
  large-object grants cannot be safely revoked. A transaction wrapper around
  global revokes would not make them safe; it would only make rollback possible
  after shared services have already been disrupted.
- **Replica path:** adds a separately billed compute/disk resource and
  asynchronous replication lag. Auth and Storage continue to use the primary.
  Rollback means route database reads back to the primary endpoint, verify TLS
  and the existing read-only grants, then remove the replica only after the
  approved usage and lag checks. Do not alter research rows or migration state.
- **Controlled primary path:** retains the existing shared-service behavior.
  Keep the application credential private and connection-limited; verify the
  expected database role, RLS, read-only transaction setup, exact allowlist,
  and sanitized logs at every release. Rollback is application/image rollback;
  do not change PUBLIC ACLs.

Before production acceptance, run the catalog query below as an authorized
read-only audit and review every returned `lo_%` overload. This does not alter
permissions:

```sql
WITH routines AS (
  SELECT p.oid, p.proowner, p.proacl,
         COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner)) AS effective_acl
  FROM pg_catalog.pg_proc AS p
  JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
  WHERE n.nspname = 'pg_catalog'
    AND pg_catalog.left(p.proname, 3) = 'lo_'
    AND p.prokind IN ('f', 'p')
), expanded AS (
  SELECT r.oid, a.grantee, a.privilege_type, a.is_grantable
  FROM routines AS r
  CROSS JOIN LATERAL pg_catalog.aclexplode(r.effective_acl) AS a
)
SELECT r.oid::regprocedure AS routine,
       pg_catalog.pg_get_userbyid(r.proowner) AS owner,
       COALESCE(bool_or(e.grantee = 0 AND e.privilege_type = 'EXECUTE'), false) AS public_execute,
       pg_catalog.has_function_privilege(current_user, r.oid, 'EXECUTE') AS current_role_execute
FROM routines AS r
LEFT JOIN expanded AS e ON e.oid = r.oid
GROUP BY r.oid, r.proowner
ORDER BY r.oid::regprocedure::text;

SELECT d.datname,
       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE r.rolname END AS grantee,
       a.privilege_type,
       a.is_grantable,
       pg_catalog.has_database_privilege(
         'medtek_dss_readonly', d.oid, a.privilege_type
       ) AS effective_for_medtek
FROM pg_catalog.pg_database AS d
CROSS JOIN LATERAL pg_catalog.aclexplode(
  COALESCE(d.datacl, pg_catalog.acldefault('d', d.datdba))
) AS a
LEFT JOIN pg_catalog.pg_roles AS r ON r.oid = a.grantee
WHERE d.datname = current_database()
ORDER BY grantee, a.privilege_type;

SELECT d.datname,
       pg_catalog.has_database_privilege(current_user, d.oid, 'CONNECT') AS can_connect,
       pg_catalog.has_database_privilege(current_user, d.oid, 'CREATE') AS can_create_schema,
       pg_catalog.has_database_privilege(current_user, d.oid, 'TEMPORARY') AS can_create_temp
FROM pg_catalog.pg_database AS d
WHERE d.datname = current_database();
```

## Alternative architecture

- A separate read-only broker is the least disruptive immediate alternative:
  browser clients never receive PostgreSQL credentials, and the broker exposes
  only fixed, authenticated GET operations using the existing scoped role.
  That is the current API pattern. It reduces exposed capability, but it does
  not remove the database-level PUBLIC TEMP or function grants from the role;
  read-only transactions and the role's lack of relation write grants remain
  required safeguards.
- For a strict database-level guarantee, use an isolated database/service
  whose owner can set the needed PUBLIC ACL baseline, or a provider-supported
  restricted connection facility. This has operational and cost implications
  and needs project-owner approval. A new Supabase project is not authorized
  by this review.
- Calling Supabase Data APIs directly with an Auth JWT is not a drop-in
  replacement: current RLS policies are scoped to the PostgreSQL application
  role, and changing their audience or authorization design needs separate
  review. Do not broaden policies to `authenticated` merely to avoid the
  broker.

## Effective-privilege verification after an approved change

Run as the restricted login in a read-only transaction and save sanitized
results:

```sql
SELECT current_user, current_database(), current_setting('transaction_read_only');
SELECT has_database_privilege(current_user, current_database(), 'CONNECT') AS can_connect,
       has_database_privilege(current_user, current_database(), 'TEMP') AS can_temp,
       has_database_privilege(current_user, current_database(), 'CREATE') AS can_create_schema;
SELECT p.oid::regprocedure AS routine,
       pg_catalog.has_function_privilege(current_user, p.oid, 'EXECUTE') AS effective_execute,
       EXISTS (
         SELECT 1
         FROM pg_catalog.aclexplode(
           COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
         ) AS acl
         WHERE acl.grantee = 0 AND acl.privilege_type = 'EXECUTE'
       ) AS public_execute
FROM pg_catalog.pg_proc AS p
JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname = 'pg_catalog' AND pg_catalog.left(p.proname, 3) = 'lo_'
  AND p.prokind IN ('f', 'p')
ORDER BY p.oid::regprocedure::text;
SELECT r.rolname, r.rolinherit, r.rolsuper, r.rolcreatedb, r.rolcreaterole,
       r.rolreplication, r.rolbypassrls, pg_has_role(r.oid, m.roleid, 'USAGE') AS inherited
FROM pg_roles r LEFT JOIN pg_auth_members m ON m.member = r.oid
WHERE r.rolname = current_user;
```

Re-run the exact 15-relation SELECT allowlist, table/column write-privilege,
RLS-policy-target, ownership, and role-membership checks from the accepted
preflight. Do not probe write-denial by attempting a write against research
objects.

## Production acceptance gate

- Provider/owner confirms the supported per-role isolation mechanism or
  explicitly accepts the documented narrower boundary.
- Review and approve any database-wide ACL change with impact and rollback.
- Verify the runtime role, memberships, ACLs, RLS, and TLS from the deployed
  environment.
- Pass authenticated and anonymous/unauthorized route tests and all six
  canonical API response hashes.
- Mount only integrity-verified private evidence read-only; keep staging
  disabled until the recovered package's pending signoff/selection is accepted
  and authenticated integration passes.
- Obtain deployment approval only after HTTPS, Secure cookies, restricted
  CORS, private backend ingress, health checks, backup/rollback, and team
  acceptance tests pass.
