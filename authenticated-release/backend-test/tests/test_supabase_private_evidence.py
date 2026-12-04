import importlib.util
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
