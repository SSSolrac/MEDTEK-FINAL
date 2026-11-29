# MedTek Auth and local development

This is the isolated authenticated development copy. The current verified local
ports are frontend `127.0.0.1:5174` and backend `127.0.0.1:8033`. The backend
launcher binds to loopback and performs a read-only PostgreSQL preflight before
starting FastAPI.

## Authentication behavior

- `POST /api/auth/login` authenticates through the existing Supabase Auth
  project. The backend accepts only its project publishable/legacy anon key.
- `POST /api/auth/signup` returns an invite-only instruction; it does not create
  users or send passwords to Supabase.
- `GET /api/auth/me` returns the approved user or an empty session and refreshes
  an expiring access token using the HttpOnly refresh cookie.
- `POST /api/auth/logout` revokes the current session where possible and clears
  both cookies.
- Password recovery and password reset are proxied through the backend; reset
  callbacks return to the frontend's `/reset-password` route.
- Confidential routes require a valid Supabase JWT and a stable Auth UUID in the
  owner-managed allowlist. Project membership and Supabase Auth membership are
  distinct; registration alone never grants MedTek access.
- JWT validation checks the project JWKS signature, issuer, `authenticated`
  audience, Auth role, expiry, subject, and approved-user UUID.
- Auth mutations require an allowed `Origin`. Cookies are HttpOnly, Secure,
  SameSite=Lax, and are never returned in JSON. Non-auth write routes are
  rejected.
- Sanitized login codes distinguish Supabase credential rejection,
  rate-limiting, and MedTek UUID authorization denial without returning
  provider response bodies or user credentials.

## Local configuration

Copy `backend-test/.env.auth.example` to the ignored
`backend-test/.env.auth`. Set the existing project URL, publishable key,
owner-approved UUID list, and allowed localhost origins. Never put a database
password, service-role/Secret key, JWT signing secret, or private signing key
in that file. The launcher prompts for the restricted PostgreSQL password
without echo and keeps it process-local.

Copy `member-frontend-test/.env.auth.example` to the ignored
`member-frontend-test/.env.auth`. Its proxy points to the authenticated API on
port 8033. Staging remains disabled. The revised-history route is served by the
authenticated API at `/api/analytics/revised-scenario`.

From WSL, start the backend:

```sh
cd /mnt/c/MedTek-Handoff/auth-dev
/home/carlo/medtek-auth-venv/bin/python ops/start_authenticated_backend.py
```

Enter the restricted database password only at the hidden prompt. Do not paste
it into chat, files, shell commands, or logs. The launcher validates TLS with
`sslmode=verify-full` and the trusted Supabase CA. It uses transaction
read-only mode and does not run migrations or write research data.

In a separate Windows terminal, start the frontend:

```powershell
Set-Location C:\MedTek-Handoff\auth-dev\member-frontend-test
npm run dev -- --mode auth --host 127.0.0.1 --port 5174
```

Both services must remain on loopback during local development. Stop each with
Ctrl+C in its own terminal. The app and proxy use same-origin `/api` calls so
session cookies are not exposed to JavaScript.

## Invite-only access operations

Project owners invite a teammate through the existing Supabase Auth invitation
flow. The teammate accepts the invitation and confirms their own account. An
owner then checks the user's stable UUID and adds only that UUID to the
backend's approved-user allowlist through the local ignored config or, for a
release, the platform secret manager. Review allowlist changes with another
owner and never authorize all `authenticated` users or every signup.

For removal, delete the UUID from the managed allowlist, reload/redeploy the
backend configuration, verify the account receives HTTP 403, and revoke that
user's Supabase Auth sessions through the approved owner workflow when project
policy requires it. The application allowlist is separate from project-role
membership. Passwords are set by each user through Supabase invite/recovery
email, not stored by MedTek.

## Known limits and production gate

- The approved PostgreSQL identity has SELECT on the 15 allowlisted relations,
  no table/column write grants, 15 role-targeted SELECT policies, and no role
  memberships. It nevertheless receives `TEMPORARY` and certain large-object
  routine EXECUTE permissions through Supabase `PUBLIC`. This is accepted only
  for controlled local development; production acceptance is pending.
- The original staging runtime package has now been recovered and its supplied
  source/runtime checksums passed. Its own manifest still records
  `signoff_status=PENDING`, `official_selection_status=PENDING`, and
  `execution_enabled=false`; keep the UI disabled until the owner accepts that
  package baseline and the authenticated route passes its own release checks.
- The six research API parity checks and the local container acceptance have
  passed at the verified checkpoint. See
  `deploy/FINAL_ACCEPTANCE_REPORT.md`; hashes are preserved in
  `ops/verify_authenticated_api_parity.py`.
- Do not publicly deploy until the database boundary, team allowlist process,
  HTTPS, production cookies, origin policy, evidence mounts, monitoring,
  backups, rollback, and owner acceptance are complete. No deployment is
  performed by this development handoff.
