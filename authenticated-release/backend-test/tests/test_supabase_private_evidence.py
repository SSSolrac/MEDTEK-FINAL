import importlib.util
import hashlib
import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import httpx


MODULE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "supabase_private_evidence.py"
sys.path.insert(0, str(MODULE_PATH.parent))
SPEC = importlib.util.spec_from_file_location("supabase_private_evidence_test", MODULE_PATH)
evidence = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules[SPEC.name] = evidence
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
        evidence._HTTP_CLIENT = None

    def tearDown(self):
        evidence._CACHE.clear()
        evidence._HTTP_CLIENT = None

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

    def test_cache_hit_revalidates_current_user_and_range_permission(self):
        raw = b"verified pinned evidence"
        digest = hashlib.sha256(raw).hexdigest()
        first_requests = []
        first_client = self.client_with(
            [
                httpx.Response(
                    200,
                    headers={"etag": '"stable-object-version"'},
                    stream=httpx.ByteStream(raw),
                ),
                httpx.Response(
                    400,
                    stream=httpx.ByteStream(
                        b'{"statusCode":"404","error":"not_found"}'
                    ),
                ),
            ],
            first_requests,
        )
        range_requests = []
        range_client = self.client_with(
            [
                httpx.Response(
                    206,
                    headers={
                        "content-range": f"bytes 0-0/{len(raw)}",
                        "etag": '"stable-object-version"',
                    },
                    stream=httpx.ByteStream(b"v"),
                ),
            ],
            range_requests,
        )
        env = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=first_client
        ):
            self.assertEqual(
                evidence.read_verified_bytes("first-user-token", digest, len(raw)), raw
            )

        evidence._HTTP_CLIENT = None
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=range_client
        ):
            self.assertEqual(
                evidence.read_verified_bytes("current-user-token", digest, len(raw)),
                raw,
            )

        method, url, headers = range_requests[0]
        self.assertEqual(method, "GET")
        self.assertTrue(url.endswith(f"sha256/{digest}/0000"))
        self.assertEqual(headers["Authorization"], "Bearer current-user-token")
        self.assertEqual(headers["Range"], "bytes=0-0")
        self.assertEqual(headers["If-Match"], '"stable-object-version"')

    def test_cache_hit_fails_closed_when_storage_revokes_read_permission(self):
        raw = b"verified pinned evidence"
        digest = hashlib.sha256(raw).hexdigest()
        first_client = self.client_with(
            [
                httpx.Response(200, stream=httpx.ByteStream(raw)),
                httpx.Response(
                    400,
                    stream=httpx.ByteStream(
                        b'{"statusCode":"404","error":"not_found"}'
                    ),
                ),
            ],
            [],
        )
        revoked_client = self.client_with(
            [
                httpx.Response(
                    403,
                    stream=httpx.ByteStream(
                        b'{"error":"Unauthorized","message":"read denied"}'
                    ),
                ),
            ],
            [],
        )
        env = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=first_client
        ):
            evidence.read_verified_bytes("approved-user-token", digest, len(raw))

        evidence._HTTP_CLIENT = None
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=revoked_client
        ):
            with self.assertRaisesRegex(
                evidence.PrivateEvidenceError, "could not be revalidated"
            ):
                evidence.read_verified_bytes("revoked-user-token", digest, len(raw))

    def test_cache_hit_rejects_range_requests_that_storage_does_not_honor(self):
        raw = b"verified pinned evidence"
        digest = hashlib.sha256(raw).hexdigest()
        first_client = self.client_with(
            [
                httpx.Response(200, stream=httpx.ByteStream(raw)),
                httpx.Response(
                    400,
                    stream=httpx.ByteStream(
                        b'{"statusCode":"404","error":"not_found"}'
                    ),
                ),
            ],
            [],
        )
        full_response_client = self.client_with(
            [httpx.Response(200, stream=httpx.ByteStream(raw))], []
        )
        env = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=first_client
        ):
            evidence.read_verified_bytes("approved-user-token", digest, len(raw))

        evidence._HTTP_CLIENT = None
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=full_response_client
        ):
            with self.assertRaisesRegex(
                evidence.PrivateEvidenceError, "could not be revalidated"
            ):
                evidence.read_verified_bytes("approved-user-token", digest, len(raw))

    def test_named_summary_is_verified_and_current_user_access_is_rechecked(self):
        raw = b"pinned compact summary"
        digest = hashlib.sha256(raw).hexdigest()
        object_name = "sha256/" + "a" * 64 + "/summary/0000"
        initial_requests = []
        initial_client = self.client_with(
            [
                httpx.Response(
                    200,
                    headers={"etag": '"summary-v1"'},
                    stream=httpx.ByteStream(raw),
                ),
            ],
            initial_requests,
        )
        access_requests = []
        access_client = self.client_with(
            [
                httpx.Response(
                    206,
                    headers={
                        "content-range": f"bytes 0-0/{len(raw)}",
                        "etag": '"summary-v1"',
                    },
                    stream=httpx.ByteStream(b"p"),
                ),
            ],
            access_requests,
        )
        env = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=initial_client
        ):
            self.assertEqual(
                evidence.read_verified_bytes_at_path(
                    "first-user-token", digest, len(raw), object_name
                ),
                raw,
            )

        method, url, headers = initial_requests[0]
        self.assertEqual(method, "GET")
        self.assertTrue(url.endswith(object_name))
        self.assertEqual(headers["Authorization"], "Bearer first-user-token")

        evidence._HTTP_CLIENT = None
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=access_client
        ):
            self.assertEqual(
                evidence.read_verified_bytes_at_path(
                    "current-user-token", digest, len(raw), object_name
                ),
                raw,
            )
        method, url, headers = access_requests[0]
        self.assertEqual(method, "GET")
        self.assertTrue(url.endswith(object_name))
        self.assertEqual(headers["Authorization"], "Bearer current-user-token")
        self.assertEqual(headers["Range"], "bytes=0-0")
        self.assertEqual(headers["If-Match"], '"summary-v1"')

    def test_named_summary_rejects_unpinned_paths(self):
        with self.assertRaisesRegex(
            evidence.PrivateEvidenceError, "object path is invalid"
        ):
            evidence._named_object_url("sha256/" + "a" * 64 + "/../../private")

    def test_named_summary_integrity_failure_is_not_cached(self):
        raw = b"wrong summary bytes"
        digest = hashlib.sha256(b"expected summary bytes").hexdigest()
        requests = []
        client = self.client_with(
            [httpx.Response(200, stream=httpx.ByteStream(raw))], requests
        )
        env = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }
        with patch.dict(evidence.os.environ, env), patch.object(
            evidence.httpx, "Client", return_value=client
        ):
            with self.assertRaisesRegex(
                evidence.PrivateEvidenceError, "integrity verification failed"
            ):
                evidence.read_verified_bytes_at_path(
                    "user-token", digest, len(raw), "sha256/" + "a" * 64 + "/summary/0000"
                )
        self.assertEqual(evidence._CACHE, {})


if __name__ == "__main__":
    unittest.main()
