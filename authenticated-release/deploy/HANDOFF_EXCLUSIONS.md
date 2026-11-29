# Files omitted from the clean implementation handoff

The developer checkout retains these historical scripts for reference. They
are not required by the authenticated application and are omitted from the
handoff archive to prevent accidental use of privileged credentials, insecure
connection modes, migrations, or unavailable staging workflows.

- `scripts/medtek_archive_adapter_probe.py` — requests a Supabase Secret API key,
  uses a privileged `postgres` login, and sets `sslmode=require`.
- `scripts/medtek_live_forecast_test.py` — prompts for a Supabase Secret API key
  and launches the legacy archive probe.
- `scripts/medtek_supabase_staging_readonly.py` — legacy staging helper
  requiring a Supabase Secret API key; staging remains unavailable.
- `scripts/medtek_migrate_main.py` and `scripts/medtek_migrate_v3.py` — prior
  migration launchers; migration is complete and must not be repeated.
- `scripts/medtek_verify_v3.py`, `scripts/medtek_verify_v3_fixed.py`,
  `scripts/medtek_verify_values.py`, and
  `scripts/verify_orm_precision_fast.py` — legacy direct database tools using
  administrator credentials and/or non-verifying `sslmode=require`; do not use
  them for the authenticated backend.
- `backend-test/database/migrate_forecast_schema.py`,
  `backend-test/database/migrate_import_registry.py`,
  `backend-test/database/migrate_staging_schema.py`,
  `backend-test/database/migrate_weighted_evaluation.py`, and
  `backend-test/database/init_db.py` — schema initialization/migration tools;
  not part of deployment runtime.

The authenticated runtime uses `medtek_dss_readonly`, `sslmode=verify-full`,
the trusted Supabase CA, and no Supabase Secret/service-role key. The historical
scripts are not deleted or modified by this packaging exclusion. They should
not be run unless separately reviewed and replaced by a least-privilege,
TLS-verified procedure.
