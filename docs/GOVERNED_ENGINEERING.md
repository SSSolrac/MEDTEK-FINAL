# Governed engineering integration

This repository contains both the existing frontend and the Python backend. The original application remains the default. `VITE_BACKEND_MODE=governed` explicitly selects the accepted, versioned-scenario review interface; its CSS is loaded lazily. Existing navigation, theme and forecast-history changes from remote main are retained.

No company records, SQLite databases, forecast CSVs, evidence bundles, installed environments or generated simulation results are included. Obtain the verified private release separately through the team's approved channel. Neither forecast scenario is officially selected. Company simulation execution is permanently disabled by the governed environment loader, and official operation is unsupported. Fixture execution requires a separate explicit development opt-in and cannot accept company records.

## Install and launch

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-governed.txt
npm ci
```

Initialize a fresh isolated state; initialization refuses a nonempty destination:

```sh
backend/.venv/bin/python backend/tools/governed.py init --private-release "$MEDTEK_PRIVATE_RELEASE_ROOT"
MEDTEK_WHATIF_FIXTURES_ENABLED=1 backend/.venv/bin/python backend/tools/governed.py serve --private-release "$MEDTEK_PRIVATE_RELEASE_ROOT" --port 8017
```

Alternatively, `init` without a private release creates an empty source-only catalog; company dashboards then report `PRIVATE_EVIDENCE_REQUIRED`. The private release is verified against its manifest before its archived seed is copied. Original files are read only.

For local review create an ignored `.env` with `VITE_BACKEND_MODE=governed`, `VITE_AUTH_MODE=preview`, `VITE_API_BASE_URL=/api`, `ENABLE_SENSITIVITY_SCENARIO=true` and `MEDTEK_DEV_API_PROXY=http://127.0.0.1:8017`. Run `npm run dev -- --host 127.0.0.1 --port 5195 --strictPort`. Preview authentication requires explicit development opt-in; production builds and unset auth mode require API authentication. Production deployment/authentication is not approved by this integration.

## Verify

```sh
node --test tests/*.test.mjs
npm run build
npm audit
backend/.venv/bin/python backend/tools/staging.py test
backend/.venv/bin/python verification/test_whatif.py
PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s verification -p test_integration_safety.py -v
```

The source-only CI deliberately skips private-artifact checks when evidence is absent. Private acceptance additionally runs `verification/test_governed.py`, `test_release.py`, `test_research.py`, `test_integration.py`, and `test_legacy_simulation.py` with `MEDTEK_PRIVATE_RELEASE_ROOT` configured. Original sales/reference sources are needed for some provenance checks. `test_legacy_simulation.py` uses old saved reports strictly as historical references; numerical engine execution is synthetic only.

The seven KPI paths, null handling, forecast accounting, source hashes, paired demand, explicit cost boundaries and approval-denial gates remain part of the governed contracts. Engineering fixture results are distinct from company results and cannot populate the business KPI/DSS namespace. Unavailable TLC, resources or recommendations are never replaced by zero.

The two forecast artifacts retain their original SHA-256 identities. Scenario A is a display primary only; Scenario B remains separate. Real company execution, adviser decisions, exact permits and adapter-aware worker/result activation require a separate approved task. Do not enable legacy worker dispatch for these proposed profiles.
