# MedTek setup on Windows

This guide is for the authenticated Stage 10 application in
`authenticated-release/`. It does not replace the original root application.
The verified Windows arrangement is a native Windows Vite frontend with its
FastAPI/PostgreSQL backend in WSL2 Ubuntu. Windows Application Control blocked
the Psycopg Windows `libpq` DLL, so do not bypass that control or force the
native driver. WSL use was approved for this project.

## 1. Get the project

### Method A — approved sanitized ZIP

Obtain the separate sanitized source handoff ZIP through the team's approved
file channel, extract it into a new folder, and open the extracted repository.
Do not overwrite an existing checkout. The large Stage 10 deployment ZIP is a
separate local handoff and is not stored in Git.

### Method B — clone the final team branch

Install Git from [git-scm.com](https://git-scm.com/install/win). If the private
repository prompts for access, use the official Git Credential Manager browser
sign-in. Never paste a GitHub password or token into chat, a script, or a
repository file.

In PowerShell, from the parent directory where the checkout should be created:

```powershell
git clone --branch "Main(FINAL)" --single-branch https://github.com/tiukrstnctln/MedTek-FE.git
Set-Location .\MedTek-FE
git branch --show-current
git status --short --branch
```

The branch command must show `Main(FINAL)`. Before updating existing work,
commit or safely back up your local changes, then run `git pull --ff-only
origin "Main(FINAL)"`. Do not copy new files over local `.env.auth` files.

## 2. Install local tools

- Install a current supported Node.js LTS release from
  [nodejs.org](https://nodejs.org/en/download/), then verify `node --version`
  and `npm --version`.
- If WSL is not installed, open PowerShell as Administrator and run
  `wsl --install -d Ubuntu`, then restart Windows if requested. Continue using
  the
  [Microsoft WSL installation guide](https://learn.microsoft.com/windows/wsl/install).
  Use your organization's normal Windows approval process if prompted.
- Verify `wsl --status` and `wsl -l -v`; Ubuntu must report version 2.
- Install Python 3.13 inside Ubuntu without replacing system Python. Keep the
  virtual environment inside your WSL home directory.

These setup commands install only inside the project/WSL environment; do not
install project packages globally.

## 3. Prepare backend configuration in WSL

Open Ubuntu (or run `wsl`) and use the checkout under `/mnt/c`:

```bash
# Install the official per-user uv Python manager, then a managed Python 3.13.
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uv python install 3.13
uv venv --python 3.13 ~/medtek-auth-venv
cd /mnt/c/MedTek-FE/authenticated-release
~/medtek-auth-venv/bin/python -m pip install -r backend-test/requirements.txt
~/medtek-auth-venv/bin/python -m pip check
cp backend-test/.env.auth.example backend-test/.env.auth
```

The installer and package source are documented by the
[official uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).
If local policy forbids this tool, use an organization-approved per-user
Python 3.13 installer and keep the system Python unchanged.

Edit `backend-test/.env.auth` locally with the existing MedTek project's URL,
project publishable key, exact owner-approved Auth UUID allowlist, and the
localhost origins required for this run. It is ignored by Git. Never put the
restricted database password, a service-role/Secret key, JWT, or account
password in this file. The starter validates missing values before starting.
Protect the file with your Windows account ACL; on a WSL-native copy also run
`chmod 600 backend-test/.env.auth`.

Obtain the database root CA from the existing project's Dashboard: **Project
Settings → Database → SSL Configuration → Download Certificate**. Verify it
is the official current certificate and place it at
`~/.config/medtek/supabase-ca.crt` with owner-only file access. Do not use
`sslmode=require` as a substitute. The API requires `sslmode=verify-full`,
which validates both CA and hostname. Connection coordinates and the restricted
login are pinned in the launcher; use only the approved `medtek_dss_readonly`
role. The launcher asks for its password in a hidden prompt and keeps it
process-local.

Obtain private advisory, forecast, and revised-history files only through the
authorized project process. They are not in Git. Verify each file against
`authenticated-release/deploy/private-evidence-manifest.json` before placing
it at the configured path. Never place these files under a frontend public
directory, in the repository's build output, or in an image layer.

## 4. Start the backend and frontend

In WSL, from `authenticated-release/`:

```bash
cd /mnt/c/MedTek-FE/authenticated-release
MEDTEK_API_PORT=8033 ~/medtek-auth-venv/bin/python ops/start_authenticated_backend.py
```

At its hidden prompt, enter the restricted PostgreSQL password. Keep that
terminal open. The preflight must report verified TLS, the expected identity,
the exact read-only relation scope, and no relation writes before Uvicorn
starts. If it blocks, stop and use the sanitized error; do not switch to an
administrator login or weaken TLS.

In a separate PowerShell window:

```powershell
Set-Location .\MedTek-FE\authenticated-release\member-frontend-test
npm ci
Copy-Item .env.auth.example .env.auth
```

Edit the ignored `.env.auth` only if needed for the local API proxy; keep it
same-origin and pointed at `http://127.0.0.1:8033`. Start Vite on loopback:

```powershell
npm run dev -- --mode auth --host 127.0.0.1 --port 5174
```

Open `http://127.0.0.1:5174`. Sign in only with an invited, confirmed,
owner-approved MedTek Auth account. Do not share passwords or recovery links.

## 5. Verify and stop safely

Run the authenticated parity helper from WSL after the backend is ready:

```bash
cd /mnt/c/MedTek-FE/authenticated-release
~/medtek-auth-venv/bin/python ops/verify_authenticated_api_parity.py
```

It prompts for the approved account interactively; do not redirect credential
prompts or tokens into logs. Run frontend checks from PowerShell:

```powershell
npm run typecheck
npm test
npm run build
```

Do not run experiments or migrations. Use only one API instance: the database
role is limited to five connections and the API pool is capped at three with
zero overflow. Stop the frontend and backend using Ctrl+C in their own
terminals. Do not run a second API against the same role while the first is
active. For future updates, fetch and fast-forward only after preserving local
configuration; never overwrite `.env.auth` or private evidence.

## Important limits

Staging remains disabled pending original signoff and official selection.
Forecast and research values come from saved verified records. Production is
not approved: the PUBLIC temporary/large-object privilege boundary, production
redirects/HTTPS/cookies, hosting, monitoring, backups, and final owner signoff
remain release gates. Regional hub reference functionality must retain its
provenance labels.
