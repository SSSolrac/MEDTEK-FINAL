# MedTek setup on macOS

This guide describes the isolated authenticated release in
`authenticated-release/`; the existing team application at the repository root
is preserved separately. The application source and lockfiles are shared, but
this macOS procedure has not been run on the receiving teammate's Mac. Verify
package compatibility and local policy before proceeding; do not weaken macOS
security controls.

## 1. Get the project

### Method A — approved sanitized ZIP

Obtain the sanitized source handoff ZIP through the team's approved file
channel and extract into a new folder. Do not overwrite an existing checkout.
The accepted deployment ZIP remains a separate local handoff file.

### Method B — clone the final team branch

Install Git from [git-scm.com](https://git-scm.com/download/mac) or use the
organization-approved package manager. For this private repository, authenticate
through the official Git Credential Manager/browser flow when prompted. Never
put a password or personal access token in chat or a file.

From Terminal, in the intended parent directory:

```bash
git clone --branch "Main(FINAL)" --single-branch https://github.com/tiukrstnctln/MedTek-FE.git
cd MedTek-FE
git branch --show-current
git status --short --branch
```

Confirm the branch prints `Main(FINAL)`. Before updates, commit or back up your
own changes, then use `git pull --ff-only origin "Main(FINAL)"`. Preserve local
ignored environment files and do not copy over them.

## 2. Install prerequisites

- Install a supported Node.js LTS release from
  [nodejs.org](https://nodejs.org/en/download/). Check `node --version` and
  `npm --version` against the checked-in package lock and Vite requirements.
- Install Python 3.13 using the official Python macOS installer or an
  organization-approved package manager. Do not replace macOS system Python.
- Confirm Git, Python, Node, available storage, and the organization's endpoint
  security policy before installing dependencies.

## 3. Configure the backend securely

Use a project-local virtual environment (not a global Python environment):

```bash
cd authenticated-release
python3.13 -m venv .venv
.venv/bin/python -m pip install -r backend-test/requirements.txt
.venv/bin/python -m pip check
cp backend-test/.env.auth.example backend-test/.env.auth
chmod 600 backend-test/.env.auth
```

Edit the ignored `.env.auth` locally with the existing project's Supabase URL,
publishable key, exact owner-approved Auth UUID allowlist, and local allowed
origins. Never put a database password, service-role/Secret key, Auth
password, JWT, or recovery token there. This application has not been
independently acceptance-tested on the receiving Mac; if the pinned binary
dependencies cannot install or pass imports, stop and report the exact package
and error rather than silently changing versions.

Download the current official project CA from the existing Supabase Dashboard
at **Project Settings → Database → SSL Configuration → Download Certificate**.
Place it at `~/.config/medtek/supabase-ca.crt` with permissions restricted to
your account. The backend requires `sslmode=verify-full`; do not switch to
`require`, disable verification, or trust an unverified downloaded file.
Use only the restricted `medtek_dss_readonly` database identity. Startup
prompts for its password without echo and keeps it process-local.

Private advisory, forecast, and revised-history files are not tracked. Obtain
them only through the authorized private evidence channel, check exact sizes
and SHA-256 values against `deploy/private-evidence-manifest.json`, and keep
them outside Git, frontend assets, and container build layers.

## 4. Start services locally

From the `authenticated-release/` directory, run the backend in Terminal 1:

```bash
MEDTEK_API_PORT=8033 .venv/bin/python ops/start_authenticated_backend.py
```

Enter the restricted PostgreSQL password only at the hidden prompt. Keep the
service bound to `127.0.0.1`. Continue only if its read-only TLS preflight
passes. Never use the database owner login as the runtime identity.

In Terminal 2:

```bash
cd member-frontend-test
npm ci
cp .env.auth.example .env.auth
chmod 600 .env.auth
npm run dev -- --mode auth --host 127.0.0.1 --port 5174
```

If the Mac-specific Node, Python, or shell environment differs, preserve the
lockfiles and report the incompatibility. Do not change the API bind address
to `0.0.0.0` for convenience. Open `http://127.0.0.1:5174` and use only a
confirmed, invited, owner-approved Auth account.

## 5. Verify, stop, and update

Run protected parity from the release root after the API is ready:

```bash
cd ..
.venv/bin/python ops/verify_authenticated_api_parity.py
```

The helper takes credentials interactively and must not have its prompt or
session data redirected to logs. Frontend checks:

```bash
cd member-frontend-test
npm run typecheck
npm test
npm run build
```

Stop each local process with Ctrl+C in its terminal. Only run one API process
against the five-connection role; the API pool is three connections with zero
overflow. Preserve `.env.auth` and evidence when updating source; use
`git status` and explicit file paths before any commit.

## Boundaries

Do not run migrations, simulations, or forecasting experiments. Staging is
disabled until original signoff and selection are accepted. The original
CENTRALIZED research recommendation and NOT_GRANTED company approval status
must remain intact. Production remains gated on database privilege acceptance,
HTTPS/cookie and redirect configuration, private evidence provisioning,
monitoring, backups, and final owner approval. No public deployment is
authorized by this setup guide.
