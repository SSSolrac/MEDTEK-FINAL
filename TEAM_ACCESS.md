# Team access and shared database coordination

GitHub access, Supabase project membership, Supabase Auth accounts, database
roles, and MedTek's approved-user list are separate forms of access. Cloning
this private repository grants none of the other permissions.

An authorized project owner should invite each teammate through the existing
Supabase Auth project. The teammate accepts the invitation and sets their own
password. The owner verifies the confirmed Auth UUID, and a second reviewer
checks that UUID before adding it to the backend `MEDTEK_AUTH_APPROVED_USER_IDS`
secret. Signup remains invite-only; an arbitrary signup must not grant access.
When access ends, remove the UUID from the allowlist and use the owner-approved
session revocation procedure if needed. Never exchange passwords, JWTs,
recovery links, or session cookies in chat.

Each local developer provisions their own ignored `.env.auth`, official CA
certificate, restricted database password, and approved private-evidence files.
Do not commit these values. See `authenticated-release/deploy/TEAM_ACCESS.md`
for the operational procedure.

## Database connection coordination

The `medtek_dss_readonly` login is limited to five database connections; the
accepted API pool allows at most three with zero overflow. Use one active API
instance at a time unless the owner has separately reviewed the total
connection budget. Stop duplicate processes before running concurrency
acceptance. The backend uses read-only transactions and TLS verification, but
the PUBLIC TEMPORARY/large-object capability remains a production gate.

## Research and approval baseline

Do not edit research results, provenance, evidence, cost assumptions,
recommendations, or approval metadata. Preserve the CENTRALIZED recommendation
and NOT_GRANTED company approval state. Keep staging disabled until its
original signoff and official selection requirements are satisfied. Never
fabricate a missing configuration or data point.
