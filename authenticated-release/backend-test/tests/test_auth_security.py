from __future__ import annotations

import time
import unittest
import os
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, Request

from api.auth import (
    AuthConfigurationError,
    AuthMiddleware,
    AuthRejected,
    AuthSettings,
    SupabaseAuthService,
    create_auth_router,
)


ISSUER = "https://unit-project.supabase.co/auth/v1"
APPROVED_EMAIL = "approved@example.test"
APPROVED_USER_ID = "123e4567-e89b-12d3-a456-426614174000"
OTHER_USER_ID = "123e4567-e89b-12d3-a456-426614174001"


class StaticJwks:
    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=self.public_key)


class AuthFixture:
    def __init__(self):
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        self.public_key = self.private_key.public_key()
        self.requests = []
        self.email_confirmed = True
        self.login_error = {"error_code": "invalid_credentials"}
        self.service = SupabaseAuthService(
            AuthSettings(
                supabase_url="https://unit-project.supabase.co",
                publishable_key="sb_publishable_unit-test-only",
                approved_user_ids=frozenset({APPROVED_USER_ID}),
                allowed_origins=("https://medtek.test", "http://localhost:5174"),
                cookie_secure=True,
                expected_project_ref="unit-project",
            ),
            transport=httpx.MockTransport(self.handle),
            jwks_client=StaticJwks(self.public_key),
        )

    def token(self, email=APPROVED_EMAIL, *, user_id=APPROVED_USER_ID, exp=None, alg="ES256"):
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": "authenticated",
            "sub": user_id,
            "role": "authenticated",
            "email": email,
            "iat": now,
            "exp": exp if exp is not None else now + 600,
            "user_metadata": {"full_name": "Test User"},
        }
        return jwt.encode(claims, self.private_key, algorithm=alg, headers={"kid": "local-test-key"})

    def session(self, email=APPROVED_EMAIL, *, user_id=APPROVED_USER_ID):
        return {
            "access_token": self.token(email, user_id=user_id),
            "refresh_token": "offline-refresh-token",
            "expires_in": 600,
            "token_type": "bearer",
            "user": {
                "id": user_id,
                "email": email,
                "email_confirmed_at": "2026-01-01T00:00:00Z" if self.email_confirmed else None,
            },
        }

    def handle(self, request):
        self.requests.append(request)
        if request.url.path.endswith("/token") and request.url.params.get("grant_type") == "password":
            payload = __import__("json").loads(request.content)
            if payload.get("password") != "correct password":
                return httpx.Response(400, json={**self.login_error, "msg": "provider details suppressed in tests"})
            user_id = APPROVED_USER_ID if payload["email"] == APPROVED_EMAIL else OTHER_USER_ID
            return httpx.Response(200, json=self.session(payload["email"], user_id=user_id))
        if request.url.path.endswith("/token") and request.url.params.get("grant_type") == "refresh_token":
            return httpx.Response(200, json=self.session())
        if request.url.path.endswith("/signup"):
            return httpx.Response(200, json={"id": "pending-confirmation"})
        if request.url.path.endswith("/logout"):
            return httpx.Response(204)
        if request.url.path.endswith("/recover"):
            return httpx.Response(200, json={})
        if request.url.path.endswith("/user") and request.method == "PUT":
            return httpx.Response(200, json={"id": APPROVED_USER_ID})
        return httpx.Response(404)


def build_test_app(fixture):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(create_auth_router(fixture.service))
    app.add_api_route("/healthz", lambda: {"status": "ok"}, methods=["GET"])
    def private_route(request: Request):
        return {"user": request.state.medtek_user["email"]}
    app.add_api_route("/api/private", private_route, methods=["GET"])
    app.add_middleware(AuthMiddleware, service=fixture.service)
    return app


class AuthSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fixture = AuthFixture()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_test_app(self.fixture)),
            base_url="https://medtek.test",
        )
        self.origin = {"Origin": "https://medtek.test"}

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_api_requires_session_and_approved_identity(self):
        self.assertEqual((await self.client.get("/healthz")).status_code, 200)
        self.assertEqual((await self.client.get("/api/private")).status_code, 401)
        self.assertEqual((await self.client.get("/__test/health")).status_code, 401)
        blocked_write = await self.client.post(
            "/api/private",
            headers=self.origin,
            json={"would_write": True},
        )
        self.assertEqual(blocked_write.status_code, 401)
        denied = await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": "unapproved@example.test", "password": "correct password"},
        )
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json()["code"], "MEDTEK_ACCESS_DENIED")
        self.assertNotIn("medtek_session", denied.headers.get("set-cookie", ""))

    async def test_supabase_credential_rejection_is_distinct_from_medtek_denial(self):
        response = await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": APPROVED_EMAIL, "password": "not the test password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "SUPABASE_CREDENTIAL_REJECTED")
        self.assertEqual(response.json()["message"], "Email or password is incorrect.")
        self.assertNotIn("provider details suppressed", response.text)

    async def test_unknown_provider_login_error_is_not_mislabeled_as_bad_credentials(self):
        self.fixture.login_error = {"code": "bad_jwt"}
        response = await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": APPROVED_EMAIL, "password": "not the test password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "SUPABASE_AUTH_REJECTED")
        self.assertEqual(
            response.json()["message"],
            "Sign-in could not be completed. Check the account and project configuration.",
        )
        self.assertNotIn("bad_jwt", response.text)
        self.assertNotIn("provider details suppressed", response.text)

    async def test_unconfirmed_auth_error_has_a_separate_sanitized_code(self):
        self.fixture.login_error = {"error_code": "email_not_confirmed"}
        response = await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": APPROVED_EMAIL, "password": "not the test password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "AUTH_ACCOUNT_UNCONFIRMED")
        self.assertNotIn("provider details suppressed", response.text)

    async def test_login_rejects_unverified_email_even_for_an_allowlisted_uuid(self):
        self.fixture.email_confirmed = False
        response = await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": APPROVED_EMAIL, "password": "correct password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("medtek_session", response.headers.get("set-cookie", ""))

    async def test_valid_supabase_identity_outside_user_id_allowlist_is_denied(self):
        token = self.fixture.token(email=APPROVED_EMAIL, user_id=OTHER_USER_ID)
        response = await self.client.get(
            "/api/private",
            headers={"Cookie": f"medtek_session={token}"},
        )
        self.assertEqual(response.status_code, 403)

    async def test_authorization_uses_stable_user_id_when_email_changes(self):
        token = self.fixture.token(email="changed-email@example.test")
        response = await self.client.get(
            "/api/private",
            headers={"Cookie": f"medtek_session={token}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user": "changed-email@example.test"})

    async def test_login_sets_http_only_secure_session_and_authorizes_api(self):
        self.client.cookies.set("medtek_session", "attacker-controlled-session")
        response = await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": APPROVED_EMAIL, "password": "correct password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], APPROVED_EMAIL)
        cookie_headers = response.headers.get_list("set-cookie")
        self.assertEqual(len(cookie_headers), 2)
        self.assertNotIn("attacker-controlled-session", "".join(cookie_headers))
        self.assertTrue(all("httponly" in value.lower() for value in cookie_headers))
        self.assertTrue(all("secure" in value.lower() for value in cookie_headers))
        self.assertTrue(all("samesite=lax" in value.lower() for value in cookie_headers))
        protected = await self.client.get("/api/private")
        self.assertEqual(protected.status_code, 200)
        self.assertEqual(protected.json(), {"user": APPROVED_EMAIL})
        self.assertEqual((await self.client.post("/api/private")).status_code, 403)

    def test_jwt_signature_issuer_audience_and_algorithm_are_enforced(self):
        valid = self.fixture.token()
        self.assertEqual(self.fixture.service.verify_access(valid)["email"], APPROVED_EMAIL)
        wrong_issuer = jwt.encode(
            {"iss": "https://attacker.test", "aud": "authenticated", "sub": "u", "role": "authenticated", "email": APPROVED_EMAIL, "iat": int(time.time()), "exp": int(time.time()) + 600},
            self.fixture.private_key,
            algorithm="ES256",
        )
        with self.assertRaises(AuthRejected):
            self.fixture.service.verify_access(wrong_issuer)
        wrong_audience = jwt.encode(
            {"iss": ISSUER, "aud": "other-app", "sub": APPROVED_USER_ID, "role": "authenticated", "email": APPROVED_EMAIL, "iat": int(time.time()), "exp": int(time.time()) + 600},
            self.fixture.private_key,
            algorithm="ES256",
        )
        with self.assertRaises(AuthRejected):
            self.fixture.service.verify_access(wrong_audience)
        attacker_key = ec.generate_private_key(ec.SECP256R1())
        bad_signature = jwt.encode(
            {"iss": ISSUER, "aud": "authenticated", "sub": "u", "role": "authenticated", "email": APPROVED_EMAIL, "iat": int(time.time()), "exp": int(time.time()) + 600},
            attacker_key,
            algorithm="ES256",
            headers={"kid": "local-test-key"},
        )
        with self.assertRaises(AuthRejected):
            self.fixture.service.verify_access(bad_signature)
        unsigned = jwt.encode(
            {"iss": ISSUER, "aud": "authenticated", "sub": "u", "role": "authenticated", "email": APPROVED_EMAIL, "iat": int(time.time()), "exp": int(time.time()) + 600},
            key=None,
            algorithm="none",
        )
        with self.assertRaises(AuthRejected):
            self.fixture.service.verify_access(unsigned)

        anonymous = jwt.encode(
            {
                "iss": ISSUER,
                "aud": "authenticated",
                "sub": APPROVED_USER_ID,
                "role": "authenticated",
                "email": APPROVED_EMAIL,
                "is_anonymous": True,
                "iat": int(time.time()),
                "exp": int(time.time()) + 600,
            },
            self.fixture.private_key,
            algorithm="ES256",
            headers={"kid": "local-test-key"},
        )
        with self.assertRaises(AuthRejected):
            self.fixture.service.verify_access(anonymous)

        malformed_subject = jwt.encode(
            {
                "iss": ISSUER,
                "aud": "authenticated",
                "sub": "not-a-uuid",
                "role": "authenticated",
                "email": APPROVED_EMAIL,
                "iat": int(time.time()),
                "exp": int(time.time()) + 600,
            },
            self.fixture.private_key,
            algorithm="ES256",
            headers={"kid": "local-test-key"},
        )
        with self.assertRaises(AuthRejected):
            self.fixture.service.verify_access(malformed_subject)

    async def test_signup_never_creates_users_or_sends_password_to_supabase(self):
        before = len(self.fixture.requests)
        response = await self.client.post(
            "/api/auth/signup",
            headers=self.origin,
            json={"name": "Outside User", "email": "outside@example.test"},
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(self.fixture.requests), before)
        self.assertIn("invitation-only", response.json()["message"])
        eligible_email = await self.client.post(
            "/api/auth/signup",
            headers=self.origin,
            json={"name": "Approved User", "email": APPROVED_EMAIL},
        )
        self.assertEqual(eligible_email.status_code, 202)
        self.assertEqual(len(self.fixture.requests), before)
        self.assertNotIn("access_token", eligible_email.text)

    async def test_password_recovery_is_generic_and_uses_fixed_loopback_redirect(self):
        response = await self.client.post(
            "/api/auth/password-recovery",
            headers=self.origin,
            json={"email": "unknown@example.test"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("If this address belongs", response.json()["message"])
        upstream = self.fixture.requests[-1]
        self.assertTrue(upstream.url.path.endswith("/recover"))
        self.assertEqual(upstream.url.params["redirect_to"], "http://localhost:5174/")
        self.assertNotIn("unknown@example.test", response.text)

    async def test_password_recovery_requires_allowed_origin(self):
        response = await self.client.post(
            "/api/auth/password-recovery",
            headers={"Origin": "https://attacker.test"},
            json={"email": APPROVED_EMAIL},
        )
        self.assertEqual(response.status_code, 403)

    async def test_password_reset_requires_approved_signed_recovery_token(self):
        recovery_token = self.fixture.token()
        response = await self.client.post(
            "/api/auth/password-reset",
            headers=self.origin,
            json={"access_token": recovery_token, "password": "new safe password"},
        )
        self.assertEqual(response.status_code, 200)
        upstream = self.fixture.requests[-1]
        self.assertEqual(upstream.method, "PUT")
        self.assertTrue(upstream.url.path.endswith("/user"))
        self.assertEqual(upstream.headers["authorization"], "Bearer " + recovery_token)
        self.assertEqual(__import__("json").loads(upstream.content), {"password": "new safe password"})

        unapproved_recovery = self.fixture.token(user_id=OTHER_USER_ID)
        reset_for_unapproved = await self.client.post(
            "/api/auth/password-reset",
            headers=self.origin,
            json={"access_token": unapproved_recovery, "password": "new safe password"},
        )
        self.assertEqual(reset_for_unapproved.status_code, 200)
        denied_api = await self.client.get(
            "/api/private", headers={"Cookie": f"medtek_session={unapproved_recovery}"}
        )
        self.assertEqual(denied_api.status_code, 403)

        malformed = await self.client.post(
            "/api/auth/password-reset",
            headers=self.origin,
            json={"access_token": "bad-token", "password": "new safe password"},
        )
        self.assertEqual(malformed.status_code, 401)

    async def test_auth_mutation_requires_allowed_origin(self):
        response = await self.client.post(
            "/api/auth/login",
            headers={"Origin": "https://attacker.test"},
            json={"email": APPROVED_EMAIL, "password": "correct password"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self.fixture.requests), 0)

    def test_service_role_key_is_rejected_by_configuration(self):
        with self.assertRaises(AuthConfigurationError):
            AuthSettings(
                supabase_url="https://unit-project.supabase.co",
                publishable_key="sb_secret_never-accepted",
                approved_user_ids=frozenset({APPROVED_USER_ID}),
                expected_project_ref="unit-project",
            )

    def test_approved_identity_configuration_requires_uuid(self):
        with self.assertRaises(AuthConfigurationError):
            AuthSettings(
                supabase_url="https://unit-project.supabase.co",
                publishable_key="sb_publishable_unit-test-only",
                approved_user_ids=frozenset({"not-a-user-id"}),
                expected_project_ref="unit-project",
            )

    def test_password_recovery_redirect_is_configurable_and_origin_bound(self):
        fixture = AuthFixture()
        settings = AuthSettings(
            supabase_url="https://unit-project.supabase.co",
            publishable_key="sb_publishable_unit-test-only",
            approved_user_ids=frozenset({APPROVED_USER_ID}),
            allowed_origins=("https://medtek.example.edu",),
            expected_project_ref="unit-project",
            recovery_redirect_url="https://medtek.example.edu/login",
        )
        fixture.service.settings = settings
        fixture.service.request_password_recovery("approved@example.test")
        request = fixture.requests[-1]
        self.assertEqual(request.url.path, "/auth/v1/recover")
        self.assertEqual(request.url.params["redirect_to"], "https://medtek.example.edu/login")

    def test_password_recovery_rejects_unapproved_redirect_origin(self):
        with self.assertRaises(AuthConfigurationError):
            AuthSettings(
                supabase_url="https://unit-project.supabase.co",
                publishable_key="sb_publishable_unit-test-only",
                approved_user_ids=frozenset({APPROVED_USER_ID}),
                allowed_origins=("https://medtek.example.edu",),
                expected_project_ref="unit-project",
                recovery_redirect_url="https://attacker.example/login",
            )

    def test_auth_settings_loads_project_and_recovery_redirect_from_environment(self):
        values = {
            "SUPABASE_URL": "https://other-project.supabase.co",
            "SUPABASE_PROJECT_REF": "other-project",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_unit-test-only",
            "MEDTEK_AUTH_APPROVED_USER_IDS": APPROVED_USER_ID,
            "MEDTEK_AUTH_ALLOWED_ORIGINS": "https://medtek.example.edu",
            "MEDTEK_AUTH_RECOVERY_REDIRECT_URL": "https://medtek.example.edu/login",
        }
        with patch.dict(os.environ, values):
            settings = AuthSettings.from_env()
        self.assertEqual(settings.expected_project_ref, "other-project")
        self.assertEqual(settings.recovery_redirect_url, "https://medtek.example.edu/login")

    async def test_expired_access_token_refreshes_and_rotates_cookie(self):
        expired = self.fixture.token(exp=int(time.time()) - 120)
        self.client.cookies.update(
            {
                "medtek_session": expired,
                "medtek_refresh": "offline-refresh-token",
            }
        )
        response = await self.client.get("/api/private")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user": APPROVED_EMAIL})
        self.assertTrue(any("medtek_session=" in value for value in response.headers.get_list("set-cookie")))
        self.assertTrue(any("grant_type=refresh_token" in str(req.url) for req in self.fixture.requests))

    async def test_expired_access_token_without_refresh_is_denied(self):
        expired = self.fixture.token(exp=int(time.time()) - 120)
        response = await self.client.get(
            "/api/private",
            headers={"Cookie": f"medtek_session={expired}"},
        )
        self.assertEqual(response.status_code, 401)

    async def test_logout_revokes_and_clears_cookies(self):
        await self.client.post(
            "/api/auth/login",
            headers=self.origin,
            json={"email": APPROVED_EMAIL, "password": "correct password"},
        )
        response = await self.client.post("/api/auth/logout", headers=self.origin)
        self.assertEqual(response.status_code, 204)
        self.assertTrue(any("/logout?scope=local" in str(req.url) for req in self.fixture.requests))
        self.assertTrue(any("max-age=0" in value.lower() for value in response.headers.get_list("set-cookie")))
        self.assertEqual((await self.client.get("/api/private")).status_code, 401)


if __name__ == "__main__":
    unittest.main()
