"""Vercel Python entrypoint for the authenticated MedTek API service."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BACKEND_ROOT = ROOT / "backend-test"
SCRIPTS_ROOT = ROOT / "scripts"

# The existing container entrypoint adds these paths before importing the API.
sys.path.insert(0, str(SCRIPTS_ROOT))
sys.path.insert(0, str(BACKEND_ROOT))

# Keep the private Storage evidence client in Vercel's traced function bundle.
# It is invoked by the API routes after authentication, but those routes import
# it lazily so they can also run in deployments that use mounted evidence files.
import supabase_private_evidence  # noqa: E402,F401

# Vercel secrets are supplied as environment variables rather than mounted
# files. Accept the official public Supabase CA PEM and materialize it in the
# function's ephemeral filesystem for psycopg's verify-full connection.
ca_pem = os.environ.get("PGSSLROOTCERT_PEM", "").strip()
if ca_pem:
    ca_path = Path(tempfile.gettempdir()) / "medtek-supabase-ca.pem"
    if not ca_path.is_file() or ca_path.read_text(encoding="utf-8") != ca_pem:
        ca_path.write_text(ca_pem + "\n", encoding="utf-8")
    os.environ["PGSSLROOTCERT"] = str(ca_path)

# Serverless instances should reserve one connection each against the shared
# restricted Supabase role's five-connection cap.
os.environ.setdefault("MEDTEK_DB_POOL_SIZE", "1")

# Vercel does not bundle the private research artifacts. Use the existing
# private Supabase Storage reader unless the deployment explicitly overrides
# the evidence backend. Without this default, the forecast routes fall back to
# nonexistent local artifact paths and report the generic evidence error.
os.environ.setdefault("MEDTEK_EVIDENCE_STORAGE_MODE", "supabase")

from medtek_authenticated_postgres_api import create_app  # noqa: E402

app = create_app()
