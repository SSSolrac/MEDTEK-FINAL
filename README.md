# MedTek Decision Support System

Decision Support System for MedTek Philippines Inc. integrating sales forecasting and logistics scenario simulation.

## Authenticated release and team setup

This repository preserves the existing root application and teammate work. The
separately versioned `authenticated-release/` tree is the accepted authenticated
Stage 10 release, with its own frontend, FastAPI backend, deployment templates,
and tests. Start with [START_HERE.txt](START_HERE.txt); use the [Windows guide](SETUP_WINDOWS.md)
or [macOS guide](SETUP_MACOS.md). Downloadable PDF guides are in
[`output/pdf/`](output/pdf/). The accepted deployment ZIP remains a separate
local handoff artifact and is not duplicated in Git.

Quick links: [technical handoff](output/pdf/MedTek_Technical_Handoff_Report.pdf) ·
[groupmate guide](output/pdf/MedTek_Groupmate_Installation_and_User_Guide.pdf) ·
[Windows setup PDF](output/pdf/MedTek_Windows_Setup_Guide.pdf) ·
[macOS setup PDF](output/pdf/MedTek_macOS_Setup_Guide.pdf) ·
[team access](TEAM_ACCESS.md) · [portable deployment](PORTABLE_DEPLOYMENT.md).

The full Markdown handoff includes the [groupmate user guide](docs/GROUPMATE_USER_GUIDE.md),
[known limitations](docs/KNOWN_LIMITATIONS.md), [final acceptance](docs/FINAL_ACCEPTANCE_REPORT.md),
[research integrity procedure](docs/RESEARCH_INTEGRITY.md),
[security review](docs/PRODUCTION_SECURITY_REVIEW.md), and
[troubleshooting guide](docs/TROUBLESHOOTING.md). The
[integration layout](docs/INTEGRATION_LAYOUT.md) explains why the accepted
release is kept alongside the original team app.

The authenticated release uses the existing Supabase project and approved
read-only database identity. It is not a public deployment approval. Production
database security acceptance and staging signoff remain open. Do not enable
staging, alter research data, or publish publicly based on this repository push.

This repository contains both the React frontend and Python/FastAPI backend.

Current distribution-model scope and isolated DSS endpoints: [Capstone distribution scope](backend/CAPSTONE_DISTRIBUTION_SCOPE.md).

## Project Structure

- src/ - React / TypeScript frontend
- tests/ - Frontend tests
- backend/analytics/ - Forecasting, simulation, KPI, cost, and recommendation logic
- backend/api/ - FastAPI application and routes
- backend/database/ - Database models and persistence utilities
- backend/services/ - Validation and recalculation services
- backend/tests/ - Backend tests
- backend/data/ - Local MedTek data, excluded from Git
- backend/requirements.txt - Python dependencies

## Data Notice

MedTek datasets are intentionally excluded from Git.

Authorized team members must obtain the approved project data bundle separately and place it inside:

backend/data/

Do not commit MedTek datasets, databases, credentials, backups, or runtime files.

## Frontend Setup

From the repository root:

    npm install

Create the frontend environment file:

    cp .env.example .env

For local development, set:

    VITE_API_BASE_URL=http://127.0.0.1:8000/api

Start the frontend:

    npm run dev

## Backend Setup

From the repository root:

    cd backend

Create a virtual environment:

    python3 -m venv .venv

Activate it:

    source .venv/bin/activate

Install dependencies:

    pip install -r requirements.txt

Create the backend environment file:

    cp .env.example .env

Never commit the real .env file.

Start the backend:

    python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

## Running the Full System

Use two Terminal windows.

Terminal 1:

    cd backend
    source .venv/bin/activate
    python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

Terminal 2, from the repository root:

    npm run dev

## Current DSS Workflow

Historical Data
→ Sales Forecasting
→ Forecast-to-Simulation Input
→ Centralized vs Decentralized Simulation
→ Service KPIs
→ Logistics Cost Comparison
→ Cost-Service Decision Support

The DSS provides decision-support evidence and does not automatically make the final business decision.

Some outputs may remain PROVISIONAL or NOT_READY when required data or approved assumptions are unavailable.

## Team Git Workflow

The accepted authenticated release is integrated on `Main(FINAL)`. Before
starting team work, confirm that branch explicitly:

    git fetch origin
    git switch "Main(FINAL)"
    git pull --ff-only origin "Main(FINAL)"

After making tested changes:

    git status
    git add <specific-files>
    git commit -m "Describe the change"
    git push origin HEAD:"refs/heads/Main(FINAL)"

Avoid using git add . when local MedTek data is present unless staged files have been checked first.

## Security

Never commit:

- .env
- backend/.env
- MedTek datasets
- database files
- .venv/
- node_modules/
- backups
- runtime archives
- credentials or API keys

Keep this repository private.

## Governed engineering review

See [the source-only integration guide](docs/GOVERNED_ENGINEERING.md) for the explicit governed mode, private-evidence separation, tests and execution restrictions. The existing application remains the default; this integration does not authorize company simulation or production deployment.
