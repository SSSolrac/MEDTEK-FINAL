import hashlib
import json
import sys
import unittest
import certifi
from pathlib import Path
from unittest.mock import patch

from fastapi import Request
from sqlalchemy import create_engine


SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verified_advisory_summary as summary_module


class VerifiedAdvisorySummaryTests(unittest.TestCase):
    def setUp(self):
        self.envelope = {
            "schema": summary_module.SUMMARY_SCHEMA,
            "generated_at_utc": summary_module.SUMMARY_GENERATED_AT,
            "calculation_version": summary_module.SUMMARY_CALCULATION_VERSION,
            "source": summary_module.SOURCE,
            "summary": {
                "official": False,
                "evaluation_status": "READY",
                "evaluation_scope": "RESEARCH_SCENARIO_ONLY",
                "official_approval_status": "NOT_GRANTED",
                "products": 476,
                "scenario_count": 2,
                "final_recommendation": {
                    "status": "READY",
                    "distribution_model": "CENTRALIZED",
                    "basis": "EXISTING_WEIGHTED_EVALUATION",
                },
            },
        }
        self.payload = summary_module.canonical_bytes(self.envelope)
        self.manifest = {
            "bytes": len(self.payload),
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        }

    def test_valid_hash_pinned_envelope_returns_only_page_projection(self):
        with (
            patch.object(summary_module, "SUMMARY_BYTES", self.manifest["bytes"]),
            patch.object(summary_module, "SUMMARY_SHA256", self.manifest["sha256"]),
        ):
            result = summary_module.validate_summary_bytes(self.payload)

        self.assertEqual(result, self.envelope["summary"])
        self.assertNotIn("source", result)

    def test_tampered_bytes_fail_before_json_is_trusted(self):
        with (
            patch.object(summary_module, "SUMMARY_BYTES", len(self.payload)),
            patch.object(summary_module, "SUMMARY_SHA256", "0" * 64),
        ):
            with self.assertRaisesRegex(
                summary_module.AdvisorySummaryError, "integrity verification failed"
            ):
                summary_module.validate_summary_bytes(self.payload)

    def test_wrong_source_binding_is_rejected_even_with_matching_file_hash(self):
        self.envelope["source"] = dict(summary_module.SOURCE)
        self.envelope["source"]["artifact_sha256"] = "0" * 64
        payload = summary_module.canonical_bytes(self.envelope)
        with (
            patch.object(summary_module, "SUMMARY_BYTES", len(payload)),
            patch.object(summary_module, "SUMMARY_SHA256", hashlib.sha256(payload).hexdigest()),
        ):
            with self.assertRaisesRegex(
                summary_module.AdvisorySummaryError, "lineage does not match"
            ):
                summary_module.validate_summary_bytes(payload)

    def test_official_or_unavailable_values_are_rejected(self):
        self.envelope["summary"]["official"] = True
        payload = summary_module.canonical_bytes(self.envelope)
        with (
            patch.object(summary_module, "SUMMARY_BYTES", len(payload)),
            patch.object(summary_module, "SUMMARY_SHA256", hashlib.sha256(payload).hexdigest()),
        ):
            with self.assertRaisesRegex(
                summary_module.AdvisorySummaryError, "summary status is invalid"
            ):
                summary_module.validate_summary_bytes(payload)

    def test_production_summary_route_uses_the_private_pinned_object_fast_path(self):
        import importlib.util
        import os

        api_path = Path(__file__).resolve().parents[2] / "scripts" / "medtek_postgres_test_api.py"
        spec = importlib.util.spec_from_file_location("medtek_summary_route_test", api_path)
        module = importlib.util.module_from_spec(spec)
        assert spec is not None and spec.loader is not None
        spec.loader.exec_module(module)
        safe_env = {
            "PGHOST": "localhost",
            "PGPORT": "5432",
            "PGDATABASE": "postgres",
            "PGUSER": "readonly-test",
            "PGPASSWORD": "test-only-unused",
            "PGSSLROOTCERT": certifi.where(),
            "MEDTEK_EVIDENCE_STORAGE_MODE": "supabase",
        }
        with patch.dict(os.environ, safe_env), patch.object(
            module, "create_engine", return_value=create_engine("sqlite:///:memory:")
        ):
            app = module.create_app()
        route = next(
            route for route in app.routes
            if getattr(route, "path", None) == "/api/simulation/capstone/advisory-summary"
        )
        request = Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/api/simulation/capstone/advisory-summary",
            "raw_path": b"/api/simulation/capstone/advisory-summary",
            "query_string": b"",
            "headers": [],
            "server": ("test", 443),
            "client": ("127.0.0.1", 12345),
            "state": {},
            "app": app,
        })
        request.state.medtek_storage_access_token = "test-user-token"
        summary = dict(self.envelope["summary"])
        import supabase_private_evidence

        try:
            with (
                patch.dict(os.environ, safe_env),
                patch.object(
                    supabase_private_evidence,
                    "read_verified_bytes_at_path",
                    return_value=b"opaque-hash-pinned-summary",
                ) as read_summary,
                patch.object(summary_module, "validate_summary_bytes", return_value=summary),
            ):
                response = route.endpoint(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(json.loads(response.body), summary)
            self.assertEqual(response.headers["cache-control"], "no-store")
            read_summary.assert_called_once_with(
                "test-user-token",
                summary_module.SUMMARY_SHA256,
                summary_module.SUMMARY_BYTES,
                summary_module.SUMMARY_OBJECT_PATH,
            )
        finally:
            app.state.db_engine.dispose()


if __name__ == "__main__":
    unittest.main()
