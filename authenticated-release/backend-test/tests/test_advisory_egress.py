"""Offline route regressions: complete responses, bounded Storage reads, no writes.

Synthetic records have their own real checksums; production pins are replaced
only inside these tests. No request contacts Supabase or a real database.
"""
import copy
import hashlib
import importlib.util
import json
import os
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import certifi
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import supabase_private_evidence as storage
import verified_advisory_summary as manifest


class AdvisoryEgressTests(unittest.TestCase):
    FULL = "/api/simulation/capstone/advisory"
    SUMMARY = FULL + "-summary"

    def test_hosted_source_references_use_only_the_pinned_private_projection(self):
        data = {"advisory": self.source["advisory_id"], "artifact": self.source["artifact_sha256"],
                "inputs": self.source["input_tables_sha256"], "rows": [
                    {"table": "lanes", "kind": "Modeled", "item": "Test", "value": 2, "unit": "days"}]}
        raw = manifest.canonical_bytes(data)
        with patch.object(storage, "read_verified_bytes_at_path", return_value=raw) as read:
            response = self.client.get("/api/simulation/capstone/references")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), data)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(read.call_args.args[-1], "medtek-private-source-references.json")
        data["inputs"] = "wrong"
        with patch.object(storage, "read_verified_bytes_at_path", return_value=manifest.canonical_bytes(data)):
            self.assertEqual(self.client.get("/api/simulation/capstone/references").status_code, 503)

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.source = dict(manifest.SOURCE)
        self.record = {
            "schema": "SCENARIO_A_CONDITIONAL_ADVISORY_V1",
            "scope": "COSTED476",
            "origin": "VALIDATED_CAPSTONE_COMPARE_NOT_HISTORICAL_RESULTS",
            "forecast_package_id": "a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982",
            "forecast_sha256": self.source["forecast_sha256"],
            "code_sha256": "dcf954aac74f6061e17795cfe168e259256ef6bd342bec0385fd5404ae9796f1",
            "input_tables_artifact": self.source["artifact_sha256"],
            "input_tables_sha256": self.source["input_tables_sha256"],
            "official": False,
            "test_fixture": "synthetic; no production research values",
        }
        self.source["advisory_id"] = self.digest(self.record)
        self.full = {
            "advisory_id": self.source["advisory_id"],
            "forecast_sha256": self.source["forecast_sha256"],
            "official": False,
            "evaluation_status": "READY",
            "evaluation_scope": "RESEARCH_SCENARIO_ONLY",
            "official_approval_status": "NOT_GRANTED",
            "products": 476,
            "scenario_evidence": {
                "CENTRALIZED": {"details": {"cost": 123.45, "unknown": None}},
                "DECENTRALIZED": {"details": {"cost": 234.56, "unknown": None}},
            },
            "final_recommendation": {
                "status": "READY",
                "distribution_model": "CENTRALIZED",
                "basis": "EXISTING_WEIGHTED_EVALUATION",
            },
            "weighted_evaluation": {"scores": [0.75, 0.65], "weights": [0.6, 0.4]},
            "export_only_detail": {"rows": [{"product": "SYNTHETIC", "quantity": 7}]},
        }
        self.source["full_response_sha256"] = self.digest(self.full)
        self.summary = {key: self.full[key] for key in (
            "official", "evaluation_status", "evaluation_scope",
            "official_approval_status", "products", "final_recommendation",
        )}
        self.summary["scenario_count"] = len(self.full["scenario_evidence"])
        self.envelope = {
            "schema": manifest.SUMMARY_SCHEMA,
            "generated_at_utc": manifest.SUMMARY_GENERATED_AT,
            "calculation_version": manifest.SUMMARY_CALCULATION_VERSION,
            "source": self.source,
            "summary": self.summary,
        }
        self.raw = manifest.canonical_bytes(self.envelope)
        self.full_raw = manifest.canonical_bytes(self.full)
        self.stack.enter_context(patch.object(manifest, "SOURCE", self.source))
        self.stack.enter_context(patch.object(manifest, "SUMMARY_BYTES", len(self.raw)))
        self.stack.enter_context(patch.object(manifest, "SUMMARY_SHA256", hashlib.sha256(self.raw).hexdigest()))
        self.stack.enter_context(patch.dict(os.environ, {
            "PGHOST": "localhost", "PGPORT": "5432", "PGDATABASE": "postgres",
            "PGUSER": "readonly-test", "PGPASSWORD": "unused-offline-test",
            "PGPASSWORD_FILE": "", "PGSSLROOTCERT": certifi.where(),
            "PGSSLMODE": "verify-full", "MEDTEK_DB_POOL_SIZE": "1",
            "MEDTEK_EVIDENCE_STORAGE_MODE": "supabase",
            "SUPABASE_URL": "https://offline.example.invalid",
            "SUPABASE_PUBLISHABLE_KEY": "offline-test-key",
        }))
        spec = importlib.util.spec_from_file_location("medtek_egress_test_api", SCRIPTS / "medtek_postgres_test_api.py")
        self.api = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.api)
        self.stack.enter_context(patch.object(self.api, "PRIVATE_ADVISORY_BYTES", len(self.full_raw)))
        # Only route behavior is under test. Avoid a platform-specific libpq
        # dependency and make it impossible to reach a production database.
        self.stack.enter_context(patch.object(
            self.api, "create_engine", side_effect=lambda *args, **kwargs: create_engine("sqlite:///:memory:")
        ))
        self.app = self.api.create_app()
        self.addCleanup(self.app.state.db_engine.dispose)
        self.db = MagicMock()
        self.db.execute.side_effect = self.query
        self.connect = self.stack.enter_context(patch.object(self.app.state.db_engine, "connect"))
        self.connect.return_value.__enter__.return_value = self.db
        self.render = self.stack.enter_context(patch(
            "services.capstone_results.conditional_advisory_response", return_value=self.full
        ))
        self.chunk_read = self.stack.enter_context(patch.object(
            storage, "read_verified_bytes", side_effect=AssertionError("No chunk downloads permitted")
        ))
        self.archive_read = self.stack.enter_context(patch.object(
            storage, "verify_streamed_object", side_effect=AssertionError("No archive downloads permitted")
        ))
        self.token = "first-test-user"

        @self.app.middleware("http")
        async def test_identity(request, call_next):
            # Production identity/allowlist behavior is tested separately below.
            request.state.medtek_storage_access_token = self.token
            return await call_next(request)

        self.requests = []
        self.storage_status = 200
        self.stored_raw = self.raw
        self.stored_full = self.full_raw
        storage._CACHE.clear()
        self.addCleanup(storage._CACHE.clear)
        self.http = httpx.Client(transport=httpx.MockTransport(self.storage_request))
        self.addCleanup(self.http.close)
        self.stack.enter_context(patch.object(storage, "_http_client", return_value=self.http))
        self.client = self.stack.enter_context(TestClient(self.app))

    @staticmethod
    def digest(value):
        return hashlib.sha256(manifest.canonical_bytes(value)).hexdigest()

    def query(self, statement, parameters):
        sql = str(statement)
        self.assertTrue(sql.strip().startswith("SELECT "), sql)
        result = MagicMock()
        if "documents" in sql:
            self.assertEqual(parameters["id"], self.source["advisory_id"])
            result.all.return_value = [(self.record,)]
        else:
            self.assertIn("artifacts", sql)
            result.all.return_value = [(self.source["artifact_bytes"],)]
        return result

    def storage_request(self, request):
        self.requests.append(request)
        self.assertEqual(request.method, "GET")
        self.assertTrue(request.url.path.endswith("medtek-private-advisory.json"), request.url)
        raw = self.stored_full
        if self.storage_status != 200:
            return httpx.Response(self.storage_status, json={"error": "offline failure"})
        if "range" in request.headers:
            self.assertEqual(request.headers["range"], "bytes=0-0")
            self.assertEqual(request.headers["if-match"], '"test-summary"')
            return httpx.Response(206, content=raw[:1], headers={
                "content-range": f"bytes 0-0/{len(raw)}", "etag": '"test-summary"',
            })
        return httpx.Response(200, content=raw, headers={"etag": '"test-summary"'})

    def test_cold_and_warm_full_responses_preserve_every_detail_and_export_field(self):
        for _ in range(2):
            response = self.client.get(self.FULL)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.content, manifest.canonical_bytes(self.full))
            self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.db.execute.call_count, 0)
        self.render.assert_not_called()
        self.assertEqual(len(self.requests), 2)
        self.assertNotIn("range", self.requests[0].headers)
        self.assertEqual(self.requests[1].headers["range"], "bytes=0-0")
        self.archive_read.assert_not_called()
        self.chunk_read.assert_not_called()

    def test_overview_then_detail_share_only_the_small_storage_object(self):
        overview = self.client.get(self.SUMMARY)
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual(overview.json(), self.summary)
        self.connect.assert_not_called()
        detail = self.client.get(self.FULL)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json(), self.full)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[1].headers["range"], "bytes=0-0")

    def test_missing_forbidden_quota_and_server_errors_never_fall_back(self):
        for status in (400, 401, 403, 404, 402, 500):
            for path in (self.SUMMARY, self.FULL):
                with self.subTest(status=status, path=path):
                    self.storage_status = status
                    result = self.client.get(path)
                    self.assertEqual(result.status_code, 503, result.text)
                    self.assertEqual(result.json()["detail"], "Verified research advisory evidence unavailable.")
        self.connect.assert_not_called()
        self.archive_read.assert_not_called()
        self.chunk_read.assert_not_called()

    def test_timeout_does_not_trigger_full_download(self):
        with patch.object(self.http, "stream", side_effect=httpx.ReadTimeout("offline")):
            for path in (self.SUMMARY, self.FULL):
                self.assertEqual(self.client.get(path).status_code, 503)
        self.connect.assert_not_called()
        self.archive_read.assert_not_called()

    def test_tampered_summary_fails_closed(self):
        self.stored_full = self.full_raw.replace(b"CENTRALIZED", b"CENTRALIZE!")
        for path in (self.SUMMARY, self.FULL):
            self.assertEqual(self.client.get(path).status_code, 503)
        self.connect.assert_not_called()
        self.assertEqual(storage._CACHE, {})

    def test_changed_full_projection_is_rejected(self):
        self.stored_full = self.full_raw.replace(b"123.45", b"123.46")
        self.assertEqual(self.client.get(self.FULL).status_code, 503)
        self.render.assert_not_called()

    def test_changed_detail_result_is_rejected_by_original_full_response_pin(self):
        changed = copy.deepcopy(self.full)
        changed["export_only_detail"]["rows"][0]["quantity"] = 8
        self.stored_full = manifest.canonical_bytes(changed)
        self.assertEqual(self.client.get(self.FULL).status_code, 503)

    def test_summary_is_derived_from_the_verified_full_response(self):
        self.assertEqual(self.client.get(self.SUMMARY).json(), self.summary)
        self.connect.assert_not_called()

    def test_warm_full_response_still_checks_current_user_and_revoked_storage_access(self):
        self.assertEqual(self.client.get(self.FULL).status_code, 200)
        self.token = "second-test-user"
        self.assertEqual(self.client.get(self.FULL).status_code, 200)
        self.assertEqual(self.requests[-1].headers["authorization"], "Bearer second-test-user")
        self.storage_status = 403
        self.assertEqual(self.client.get(self.FULL).status_code, 503)
        self.assertEqual(self.db.execute.call_count, 0)

    def test_unsigned_requests_are_rejected_before_storage_or_database_access(self):
        from api.auth import AuthMiddleware
        from tests.test_auth_security import AuthFixture
        # Use a fresh app because TestClient has already built the first stack.
        app = self.api.create_app()
        self.addCleanup(app.state.db_engine.dispose)
        app.add_middleware(AuthMiddleware, service=AuthFixture().service)
        with TestClient(app) as client:
            for path in (self.SUMMARY, self.FULL):
                self.assertEqual(client.get(path).status_code, 401)
        self.assertEqual(self.requests, [])

    def test_local_mounted_evidence_still_verifies_files_without_modifying_them(self):
        artifact_bytes = b"synthetic local archive"
        forecast_bytes = b"synthetic local forecast"
        self.source.update({
            "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
            "artifact_bytes": len(artifact_bytes),
            "forecast_sha256": hashlib.sha256(forecast_bytes).hexdigest(),
            "forecast_bytes": len(forecast_bytes),
        })
        self.record.update({
            "input_tables_artifact": self.source["artifact_sha256"],
            "forecast_sha256": self.source["forecast_sha256"],
        })
        self.source["advisory_id"] = self.digest(self.record)
        self.full["advisory_id"] = self.source["advisory_id"]
        self.source["full_response_sha256"] = self.digest(self.full)
        with TemporaryDirectory() as directory:
            artifact = Path(directory) / "archive"
            forecast = Path(directory) / "forecast.csv"
            artifact.write_bytes(artifact_bytes)
            forecast.write_bytes(forecast_bytes)
            with patch.dict(os.environ, {
                "MEDTEK_EVIDENCE_STORAGE_MODE": "local",
                "MEDTEK_ADVISORY_ARTIFACT_PATH": str(artifact),
                "MEDTEK_ADVISORY_FORECAST_PATH": str(forecast),
            }):
                response = self.client.get(self.FULL)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), self.full)
                self.assertEqual(self.client.get(self.SUMMARY).json(), self.summary)
                self.assertEqual(artifact.read_bytes(), artifact_bytes)
                self.assertEqual(forecast.read_bytes(), forecast_bytes)
                artifact.write_bytes(b"tampered local archive")
                self.assertEqual(self.client.get(self.FULL).status_code, 503)
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
