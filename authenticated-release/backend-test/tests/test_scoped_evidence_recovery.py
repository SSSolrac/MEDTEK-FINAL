from __future__ import annotations

import hashlib
import io
import sys
import time
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from uuid import uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ops"))
from recover_advisory_evidence_user_auth import (
    ISSUER,
    ROOT,
    authenticate_existing_user,
    download_chunks,
    publish_verified,
    probe_storage_read_access,
)


class StaticJwks:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=self.key)


class FakeStorageResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class FakeStorageOpener:
    def __init__(self, body: bytes, expected_key: str):
        self.body = body
        self.expected_key = expected_key
        self.paths = []

    def open(self, request, timeout):
        self.paths.append(request.full_url)
        assert request.get_method() == "GET"
        assert timeout == 180
        assert request.get_header("Apikey") == self.expected_key
        assert request.get_header("Authorization") == "Bearer local-auth-token"
        if len(self.paths) == 1:
            return FakeStorageResponse(self.body)
        raise HTTPError(request.full_url, 404, "not found", {}, None)


class FakeRangeResponse(io.BytesIO):
    status = 206

    def __init__(self, byte_count: int):
        super().__init__(b"x")
        self.headers = {"Content-Range": f"bytes 0-0/{byte_count}"}


class FakeRangeStorageOpener:
    def __init__(self, chunk_sizes: list[int], expected_key: str):
        self.chunk_sizes = chunk_sizes
        self.expected_key = expected_key
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        index = len(self.requests) - 1
        assert request.get_method() == "GET"
        assert request.get_header("Range") == "bytes=0-0"
        assert request.get_header("Apikey") == self.expected_key
        assert request.get_header("Authorization") == "Bearer local-auth-token"
        assert timeout == 30
        return FakeRangeResponse(self.chunk_sizes[index])


class ScopedEvidenceRecoveryTests(unittest.TestCase):
    def test_recovery_root_is_isolated_auth_dev_copy(self):
        self.assertEqual(ROOT, Path(__file__).resolve().parents[2])
        self.assertNotEqual(ROOT, Path("/mnt/c/MedTek-Handoff/source"))

    def test_authenticates_existing_confirmed_user_and_verifies_jwt(self):
        private = ec.generate_private_key(ec.SECP256R1())
        uid = str(uuid4())
        email = "owner@example.test"
        now = int(time.time())
        token = jwt.encode(
            {
                "iss": ISSUER,
                "aud": "authenticated",
                "sub": uid,
                "role": "authenticated",
                "email": email,
                "iat": now,
                "exp": now + 600,
            },
            private,
            algorithm="ES256",
            headers={"kid": "local-key"},
        )

        def handler(request):
            self.assertIn("/token?grant_type=password", str(request.url))
            payload = __import__("json").loads(request.content)
            self.assertEqual(payload["password"], "not-logged")
            return httpx.Response(
                200,
                json={
                    "access_token": token,
                    "user": {"id": uid, "email": email, "email_confirmed_at": "2026-01-01T00:00:00Z"},
                },
            )

        def client_factory(**kwargs):
            return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)

        actual_uid, actual_token = authenticate_existing_user(
            email,
            "not-logged",
            "sb_publishable_test-only",
            client_factory=client_factory,
            jwks_client=StaticJwks(private.public_key()),
        )
        self.assertEqual(actual_uid, uid)
        self.assertEqual(actual_token, token)

    def test_scoped_storage_gets_are_ordered_and_hash_verified(self):
        body = b"one ordered object chunk"
        expected = hashlib.sha256(body).hexdigest()
        opener = FakeStorageOpener(body, "sb_publishable_test-only")
        with unittest.mock.patch("recover_advisory_evidence_user_auth.STORAGE_BASE", "https://example.test/storage/"):
            with unittest.mock.patch("recover_advisory_evidence_user_auth.os.chmod"):
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    target = Path(tmp) / "artifact.part"
                    chunks, size, digest = download_chunks(
                        "local-auth-token",
                        "sb_publishable_test-only",
                        expected,
                        len(body),
                        target,
                        opener=opener,
                    )
                    self.assertEqual((chunks, size, digest), (1, len(body), expected))
                    self.assertEqual(target.read_bytes(), body)
                    self.assertTrue(opener.paths[0].endswith(f"sha256/{expected}/0000"))
                    self.assertTrue(opener.paths[1].endswith(f"sha256/{expected}/0001"))

    def test_storage_permission_probe_reads_only_one_byte_from_each_chunk(self):
        opener = FakeRangeStorageOpener([12, 18], "sb_publishable_test-only")
        with unittest.mock.patch("recover_advisory_evidence_user_auth.STORAGE_BASE", "https://example.test/storage/"):
            count = probe_storage_read_access(
                "local-auth-token",
                "sb_publishable_test-only",
                "a" * 64,
                30,
                expected_chunks=2,
                opener=opener,
            )
        self.assertEqual(count, 2)
        self.assertTrue(opener.requests[0].full_url.endswith("sha256/" + "a" * 64 + "/0000"))
        self.assertTrue(opener.requests[1].full_url.endswith("sha256/" + "a" * 64 + "/0001"))

    def test_publication_checks_all_files_before_creating_any_destination(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first.part"
            second = root / "second.part"
            first.write_bytes(b"verified first")
            second.write_bytes(b"bad second")
            first_destination = root / "published" / "first"
            second_destination = root / "published" / "second"
            with self.assertRaisesRegex(RuntimeError, "staged evidence changed"):
                publish_verified(
                    [
                        (first, first_destination, len(b"verified first"), hashlib.sha256(b"verified first").hexdigest()),
                        (second, second_destination, 12, hashlib.sha256(b"verified second").hexdigest()),
                    ]
                )
            self.assertFalse(first_destination.exists())
            self.assertFalse(second_destination.exists())


if __name__ == "__main__":
    unittest.main()
