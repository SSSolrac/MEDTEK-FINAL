import importlib.util
import hashlib
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import httpx


MODULE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "supabase_private_evidence.py"
SPEC = importlib.util.spec_from_file_location("supabase_private_evidence_test", MODULE_PATH)
evidence = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(evidence)


class SafeStorageErrorDetailTests(unittest.TestCase):
    def test_extracts_safe_fields_from_streamed_storage_error(self):
        response = httpx.Response(
            400,
            stream=httpx.ByteStream(
                b'{"statusCode":"400","error":"InvalidRequest",'
                b'"message":"bad request for user@example.com"}'
            ),
        )
        detail = evidence._safe_response_detail(response)
        self.assertIn("InvalidRequest", detail)
        self.assertIn("[redacted-email]", detail)
        self.assertNotIn("user@example.com", detail)

    def test_rejects_oversized_error_body_without_reading_it_all(self):
        response = httpx.Response(400, stream=httpx.ByteStream(b"{" + b"x" * 5000))
        self.assertEqual(evidence._safe_response_detail(response), "")

    def test_redacts_bearer_and_jwt_values(self):
        response = httpx.Response(
            400,
            stream=httpx.ByteStream(
                b'{"error":"Bearer secret-value",'
                b'"message":"eyJhbGci.eyJzdWI.abc"}'
            ),
        )
        detail = evidence._safe_response_detail(response)
        self.assertIn("Bearer [redacted]", detail)
        self.assertIn("[redacted-jwt]", detail)
        self.assertNotIn("secret-value", detail)


class SupabaseChunkDownloadTests(unittest.TestCase):
    def setUp(self):
        evidence._CACHE.clear()

    def tearDown(self):
        evidence._CACHE.clear()

    def client_with(self, responses, requested_urls):
        class Client:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def stream(self, method, url, headers):
                requested_urls.append((method, url, headers))
                return nullcontext(responses.pop(0))

        return Client()

    def test_supabase_embedded_404_ends_a_valid_chunk_sequence(self):
        raw = b"verified production forecast evidence"
        digest = hashlib.sha256(raw).hexdigest()
        missing = httpx.Response(
            400,
            stream=httpx.ByteStream(
                b'{"statusCode":"404","error":"not_found",'
                b'"message":"Object not found"}'
            ),
        )
        responses = [
            httpx.Response(200, stream=httpx.ByteStream(raw[:12])),
            httpx.Response(200, stream=httpx.ByteStream(raw[12:])),
            missing,
        ]
        requested = []
        client = self.client_with(responses, requested)
        with patch.dict(
            evidence.os.environ,
            {
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
            },
        ), patch.object(evidence.httpx, "Client", return_value=client):
            result = evidence.read_verified_bytes("user-token", digest, len(raw))

        self.assertEqual(result, raw)
        self.assertEqual(len(requested), 3)
        self.assertTrue(requested[0][1].endswith(f"sha256/{digest}/0000"))
        self.assertTrue(requested[1][1].endswith(f"sha256/{digest}/0001"))
        self.assertTrue(requested[2][1].endswith(f"sha256/{digest}/0002"))

    def test_missing_first_chunk_does_not_pass_integrity_validation(self):
        raw = b"expected forecast"
        digest = hashlib.sha256(raw).hexdigest()
        missing = httpx.Response(
            400,
            stream=httpx.ByteStream(
                b'{"statusCode":"404","error":"not_found",'
                b'"message":"Object not found"}'
            ),
        )
        requested = []
        client = self.client_with([missing], requested)
        with patch.dict(
            evidence.os.environ,
            {
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
            },
        ), patch.object(evidence.httpx, "Client", return_value=client):
            with self.assertRaises(evidence.PrivateEvidenceError):
                evidence.read_verified_bytes("user-token", digest, len(raw))


if __name__ == "__main__":
    unittest.main()
