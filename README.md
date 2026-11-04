# MedTek Decision Support System

Decision Support System for MedTek Philippines Inc. integrating sales forecasting and logistics scenario simulation.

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

Before starting work:

    git pull origin main

After making tested changes:

    git status
    git add <specific-files>
    git commit -m "Describe the change"
    git push origin main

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
