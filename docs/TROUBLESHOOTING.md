# MedTek troubleshooting

## Backend cannot connect to PostgreSQL

Confirm the hidden prompt uses the `medtek_dss_readonly` database password,
not a Supabase Dashboard or Auth password. Verify host, port, CA certificate,
and `PGSSLMODE=verify-full`; never disable hostname/certificate verification.
The startup preflight checks identity, grants, RLS, TLS, and research row
visibility before binding the API. Do not substitute the `postgres` owner or a
Secret/service-role key.

## Connection limit or pool errors

The role has a five-connection limit. The API uses pool size three and zero
overflow. Avoid running duplicate API instances or the legacy baseline at the
same time. Stop the older instance cleanly before acceptance tests; do not
raise limits without owner review.

## Missing advisory or revised-history data

The private artifacts are not in Git. Provision original files only through
the authorized private process, verify size and SHA-256 against
`authenticated-release/deploy/private-evidence-manifest.json`, and mount them
read-only. Do not recreate or fabricate them. Missing or invalid inputs should
produce an unavailable status.

## Authentication or access denied

Distinguish Supabase Auth credential errors from MedTek UUID allowlist denial.
Use only a confirmed invited Auth user whose UUID was approved by an owner.
Check the exact local Supabase URL, publishable key, allowed origin, callback,
and UUID allowlist without printing credentials. Respect Auth rate limits; do
not repeatedly submit logins or recovery requests.

## Browser displays unavailable values

Check that the frontend proxy targets the authenticated API port, the user has
an approved session, and the expected saved-data route is used. Read browser
network results and sanitized backend status. Do not interpret health 200 or
mocked fixtures as proof that live values loaded. Staging remains unavailable
until its original approval requirements pass.
