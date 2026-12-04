"""Supabase Auth proxy, cookie sessions, and API authorization.

This module uses only a Supabase publishable/legacy anon key. It never requires
an Auth admin or service-role credential. Access tokens are verified against
the project's public JWKS before an approved Auth user ID can reach confidential APIs.
"""
from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from jwt import PyJWKClient
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint


DEFAULT_ORIGINS = (
    "http://localhost:5174",
    "http://127.0.0.1:5174",
)
MEDTEK_PROJECT_REF = "dsyzmijfbjhuwcpqomho"
ALLOWED_JWT_ALGORITHMS = ("ES256", "RS256")
ACCESS_COOKIE = "medtek_session"
REFRESH_COOKIE = "medtek_refresh"


class AuthConfigurationError(RuntimeError):
    pass


class AuthRejected(Exception):
    def __init__(
        self,
        status: int = 401,
        message: str = "Sign-in failed.",
        code: str | None = None,
    ):
        self.status = status
        self.message = message
        self.code = code or {
            401: "AUTHENTICATION_FAILED",
            403: "AUTHORIZATION_DENIED",
            429: "AUTH_RATE_LIMITED",
            503: "AUTH_SERVICE_UNAVAILABLE",
        }.get(status, "AUTH_REQUEST_REJECTED")
        super().__init__(message)


class ExpiredAccessToken(AuthRejected):
    pass


@dataclass(frozen=True)
class AuthSettings:
    supabase_url: str
    publishable_key: str
    approved_user_ids: frozenset[str]
    allowed_origins: tuple[str, ...] = DEFAULT_ORIGINS
    cookie_secure: bool = True
    access_cookie: str = ACCESS_COOKIE
    refresh_cookie: str = REFRESH_COOKIE
    refresh_max_age: int = 60 * 60 * 24 * 14
    request_timeout: float = 8.0
    expected_project_ref: str = MEDTEK_PROJECT_REF
    recovery_redirect_url: str | None = None

    @property
    def issuer(self) -> str:
        return self.supabase_url.rstrip("/") + "/auth/v1"

    @property
    def jwks_url(self) -> str:
        return self.issuer + "/.well-known/jwks.json"

    def __post_init__(self) -> None:
        parsed = urlsplit(self.supabase_url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != f"{self.expected_project_ref}.supabase.co"
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise AuthConfigurationError("SUPABASE_URL must be the HTTPS project URL.")
        if not re.fullmatch(r"[a-z0-9-]{1,63}", self.expected_project_ref):
            raise AuthConfigurationError("SUPABASE_PROJECT_REF has an invalid format.")
        if not _is_publishable_key(self.publishable_key):
            raise AuthConfigurationError(
                "SUPABASE_PUBLISHABLE_KEY must be a publishable or legacy anon key; privileged keys are rejected."
            )
        try:
            normalized_ids = frozenset(str(UUID(value)) for value in self.approved_user_ids)
        except (ValueError, TypeError, AttributeError) as exc:
            raise AuthConfigurationError("Approved Auth user IDs must be UUIDs.") from exc
        if not normalized_ids:
            raise AuthConfigurationError("At least one approved Auth user ID is required.")
        object.__setattr__(self, "approved_user_ids", normalized_ids)
        if not self.allowed_origins or any("*" in origin for origin in self.allowed_origins):
            raise AuthConfigurationError("Auth origins must be explicit and non-empty.")
        for origin in self.allowed_origins:
            parsed_origin = urlsplit(origin)
            if (
                parsed_origin.scheme not in {"http", "https"}
                or not parsed_origin.hostname
                or parsed_origin.username
                or parsed_origin.password
                or parsed_origin.path not in {"", "/"}
                or parsed_origin.query
                or parsed_origin.fragment
                or (
                    parsed_origin.scheme == "http"
                    and parsed_origin.hostname not in {"localhost", "127.0.0.1", "::1"}
                )
            ):
                raise AuthConfigurationError("Auth origins must be HTTPS, except for loopback development origins.")
        if self.recovery_redirect_url is not None:
            recovery = urlsplit(self.recovery_redirect_url)
            recovery_origin = f"{recovery.scheme}://{recovery.netloc}"
            if (
                recovery_origin not in self.allowed_origins
                or recovery.username
                or recovery.password
                or recovery.query
                or recovery.fragment
                or not recovery.path.startswith("/")
            ):
                raise AuthConfigurationError(
                    "MEDTEK_AUTH_RECOVERY_REDIRECT_URL must be a fixed path on an explicitly allowed origin."
                )
        if self.refresh_max_age < 60 or self.refresh_max_age > 60 * 60 * 24 * 30:
            raise AuthConfigurationError("Refresh-cookie lifetime must be 1–30 days.")

    @classmethod
    def from_env(cls) -> "AuthSettings":
        url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
        project_ref = os.getenv("SUPABASE_PROJECT_REF", MEDTEK_PROJECT_REF).strip()
        approved_ids = frozenset(
            value.strip().lower()
            for value in os.getenv("MEDTEK_AUTH_APPROVED_USER_IDS", "").split(",")
            if value.strip()
        )
        if not url or not key:
            raise AuthConfigurationError(
                "SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY are required."
            )
        if not approved_ids:
            raise AuthConfigurationError(
                "MEDTEK_AUTH_APPROVED_USER_IDS must contain at least one approved Supabase Auth user UUID."
            )
        origins = tuple(
            value.strip().rstrip("/")
            for value in os.getenv(
                "MEDTEK_AUTH_ALLOWED_ORIGINS", ",".join(DEFAULT_ORIGINS)
            ).split(",")
            if value.strip()
        )
        secure_value = os.getenv("MEDTEK_AUTH_COOKIE_SECURE", "true").casefold()
        if secure_value not in {"true", "false"}:
            raise AuthConfigurationError("MEDTEK_AUTH_COOKIE_SECURE must be true or false.")
        if secure_value == "false" and os.getenv("MEDTEK_ENVIRONMENT") != "development":
            raise AuthConfigurationError(
                "Insecure auth cookies are allowed only in explicit development mode."
            )
        return cls(
            supabase_url=url,
            publishable_key=key,
            approved_user_ids=approved_ids,
            allowed_origins=origins,
            cookie_secure=(secure_value == "true"),
            expected_project_ref=project_ref,
            recovery_redirect_url=(
                os.getenv("MEDTEK_AUTH_RECOVERY_REDIRECT_URL", "").strip() or None
            ),
        )


def _is_publishable_key(value: str) -> bool:
    if value.startswith("sb_publishable_"):
        return True
    if not value.startswith("eyJ"):
        return False
    try:
        payload = value.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        role = json.loads(base64.urlsafe_b64decode(payload)).get("role")
        return role == "anon"
    except (IndexError, ValueError, TypeError, json.JSONDecodeError):
        return False


class SupabaseAuthService:
    def __init__(self, settings: AuthSettings, *, transport=None, jwks_client=None):
        self.settings = settings
        self.transport = transport
        self.jwks_client = jwks_client or PyJWKClient(
            settings.jwks_url,
            timeout=settings.request_timeout,
            cache_jwk_set=True,
            lifespan=600,
        )

    def _request(self, method: str, path: str, *, payload=None, access_token=None):
        headers = {"apikey": self.settings.publishable_key, "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if access_token:
            headers["Authorization"] = "Bearer " + access_token
        try:
            with httpx.Client(
                timeout=self.settings.request_timeout,
                transport=self.transport,
                follow_redirects=False,
            ) as client:
                response = client.request(
                    method,
                    self.settings.issuer + path,
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError:
            raise AuthRejected(
                503,
                "Authentication service is unavailable.",
                code="SUPABASE_UNAVAILABLE",
            ) from None
        if response.status_code >= 400:
            provider_code = None
            try:
                provider_payload = response.json()
            except ValueError:
                provider_payload = None
            if isinstance(provider_payload, dict):
                for field in ("error_code", "code", "error"):
                    value = provider_payload.get(field)
                    if isinstance(value, str) and re.fullmatch(r"[a-z0-9_]{1,64}", value):
                        provider_code = value
                        break
            if response.status_code in (400, 401, 422):
                password_login = path.startswith("/token?grant_type=password")
                if password_login and provider_code == "email_not_confirmed":
                    raise AuthRejected(
                        401,
                        "A confirmed existing account is required.",
                        code="AUTH_ACCOUNT_UNCONFIRMED",
                    )
                if password_login and provider_code == "invalid_credentials":
                    raise AuthRejected(
                        401,
                        "Email or password is incorrect.",
                        code="SUPABASE_CREDENTIAL_REJECTED",
                    )
                raise AuthRejected(
                    401,
                    "Sign-in could not be completed. Check the account and project configuration."
                    if password_login
                    else "Authentication request was rejected.",
                    code="SUPABASE_AUTH_REJECTED" if password_login else "SUPABASE_REQUEST_REJECTED",
                )
            if response.status_code == 429:
                raise AuthRejected(
                    429,
                    "Too many attempts. Try again later.",
                    code="SUPABASE_RATE_LIMITED",
                )
            raise AuthRejected(503, "Authentication service is unavailable.")
        if response.status_code == 204 or not response.content:
            return {}
        try:
            data = response.json()
        except ValueError:
            raise AuthRejected(503, "Authentication service returned an invalid response.") from None
        if not isinstance(data, dict):
            raise AuthRejected(503, "Authentication service returned an invalid response.")
        return data

    def login(self, email: str, password: str) -> dict:
        data = self._request(
            "POST",
            "/token?grant_type=password",
            payload={"email": email, "password": password},
        )
        return self._session(data)

    def refresh(self, refresh_token: str) -> dict:
        data = self._request(
            "POST", "/token?grant_type=refresh_token", payload={"refresh_token": refresh_token}
        )
        return self._session(data)

    def logout(self, access_token: str | None) -> None:
        if access_token:
            try:
                # A bare Supabase /logout defaults to global sign-out. MedTek
                # must revoke only this browser's session so it does not sign
                # the user out of other apps or devices.
                self._request("POST", "/logout?scope=local", access_token=access_token)
            except AuthRejected:
                pass

    def request_password_recovery(self, email: str) -> None:
        # Use a fixed configured first-party origin; callers cannot choose an
        # arbitrary redirect. Prefer loopback for local development.
        redirect = self.settings.recovery_redirect_url
        redirect_origin = next(
            (
                origin for origin in self.settings.allowed_origins
                if urlsplit(origin).scheme == "http"
                and urlsplit(origin).hostname in {"localhost", "127.0.0.1", "::1"}
            ),
            self.settings.allowed_origins[0],
        )
        if redirect is None:
            redirect = redirect_origin.rstrip("/") + "/"
        from urllib.parse import urlencode
        self._request(
            "POST",
            "/recover?" + urlencode({"redirect_to": redirect}),
            payload={"email": email},
        )

    def complete_password_recovery(self, access_token: str, password: str) -> None:
        # Password recovery is self-service account ownership verification.
        # A valid Supabase-signed token can update only its own Auth identity;
        # MedTek's app allowlist remains enforced at login and API authorization.
        self.verify_access(access_token)
        self._request(
            "PUT", "/user", payload={"password": password}, access_token=access_token
        )

    def is_approved_user_id(self, user_id: str) -> bool:
        try:
            normalized = str(UUID(user_id))
        except (ValueError, TypeError, AttributeError):
            return False
        return normalized in self.settings.approved_user_ids

    def _session(self, data: dict) -> dict:
        access = data.get("access_token")
        refresh = data.get("refresh_token")
        account = data.get("user")
        if not isinstance(access, str) or not isinstance(refresh, str) or not isinstance(account, dict):
            raise AuthRejected(401, "Authentication could not be completed.")
        claims = self.verify_access(access)
        user = self.user_from_claims(claims)
        try:
            account_id = str(UUID(account.get("id", "")))
        except (ValueError, TypeError, AttributeError):
            raise AuthRejected(401, "Authentication could not be completed.") from None
        account_email = account.get("email")
        confirmed_at = account.get("email_confirmed_at") or account.get("confirmed_at")
        if (
            account_id != user["id"]
            or not isinstance(account_email, str)
            or account_email.strip().casefold() != user["email"]
            or not confirmed_at
        ):
            raise AuthRejected(
                401,
                "A confirmed existing account is required.",
                code="AUTH_ACCOUNT_UNCONFIRMED",
            )
        if not self.is_approved_user_id(user["id"]):
            # Do not issue an application session for an unapproved account.
            raise AuthRejected(
                403,
                "This account is not approved for MedTek access.",
                code="MEDTEK_ACCESS_DENIED",
            )
        return {
            "access_token": access,
            "refresh_token": refresh,
            "expires_in": min(max(int(data.get("expires_in", 3600)), 60), 86400),
            "user": user,
        }

    def verify_access(self, token: str) -> dict:
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm not in ALLOWED_JWT_ALGORITHMS:
                raise AuthRejected()
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=[algorithm],
                audience="authenticated",
                issuer=self.settings.issuer,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
                leeway=30,
            )
            if (
                claims.get("role") != "authenticated"
                or claims.get("is_anonymous") is True
                or not isinstance(claims.get("sub"), str)
            ):
                raise AuthRejected()
            try:
                claims["sub"] = str(UUID(claims["sub"]))
            except (ValueError, TypeError, AttributeError):
                raise AuthRejected() from None
            return claims
        except jwt.ExpiredSignatureError:
            raise ExpiredAccessToken(401, "Session expired.") from None
        except AuthRejected:
            raise
        except Exception:
            raise AuthRejected(401, "Authentication is required.") from None

    @staticmethod
    def user_from_claims(claims: dict) -> dict:
        email = claims.get("email")
        if not isinstance(email, str) or not email.strip():
            raise AuthRejected(401, "Authentication is required.")
        metadata = claims.get("user_metadata")
        name = metadata.get("full_name") if isinstance(metadata, dict) else None
        if not isinstance(name, str) or not name.strip():
            name = metadata.get("name") if isinstance(metadata, dict) else None
        if not isinstance(name, str) or not name.strip():
            name = email.split("@", 1)[0]
        return {"id": claims["sub"], "name": name.strip(), "email": email.strip().casefold()}


def auth_error(error: AuthRejected) -> JSONResponse:
    return JSONResponse(
        status_code=error.status,
        content={"code": error.code, "message": error.message},
        headers={"Cache-Control": "no-store"},
    )


def set_session_cookies(response: Response, session: dict, settings: AuthSettings) -> None:
    access_max_age = int(session["expires_in"])
    common = {"httponly": True, "secure": settings.cookie_secure, "samesite": "lax", "path": "/"}
    response.set_cookie(
        settings.access_cookie,
        session["access_token"],
        max_age=access_max_age,
        **common,
    )
    response.set_cookie(
        settings.refresh_cookie,
        session["refresh_token"],
        max_age=settings.refresh_max_age,
        **common,
    )
    response.headers["Cache-Control"] = "no-store"


def clear_session_cookies(response: Response, settings: AuthSettings) -> None:
    common = {"httponly": True, "secure": settings.cookie_secure, "samesite": "lax", "path": "/"}
    response.delete_cookie(settings.access_cookie, **common)
    response.delete_cookie(settings.refresh_cookie, **common)
    response.headers["Cache-Control"] = "no-store"


def create_auth_router(service: SupabaseAuthService) -> APIRouter:
    router = APIRouter(prefix="/api/auth", tags=["Authentication"])
    settings = service.settings

    @router.get("/me")
    def me(request: Request):
        token = request.cookies.get(settings.access_cookie)
        if not token:
            response = JSONResponse({"user": None}, headers={"Cache-Control": "no-store"})
            return response
        try:
            claims = service.verify_access(token)
            user = service.user_from_claims(claims)
            if not service.is_approved_user_id(user["id"]):
                raise AuthRejected(403, "This account is not approved for MedTek access.")
            response = JSONResponse({"user": user}, headers={"Cache-Control": "no-store"})
            return response
        except ExpiredAccessToken:
            refresh_token = request.cookies.get(settings.refresh_cookie)
            if not refresh_token:
                response = JSONResponse({"user": None}, headers={"Cache-Control": "no-store"})
                clear_session_cookies(response, settings)
                return response
            try:
                session = service.refresh(refresh_token)
            except AuthRejected:
                response = JSONResponse({"user": None}, headers={"Cache-Control": "no-store"})
                clear_session_cookies(response, settings)
                return response
            response = JSONResponse({"user": session["user"]}, headers={"Cache-Control": "no-store"})
            set_session_cookies(response, session, settings)
            return response
        except AuthRejected as error:
            return auth_error(error)

    @router.post("/login")
    def login(payload: dict):
        email = payload.get("email")
        password = payload.get("password")
        if not isinstance(email, str) or not isinstance(password, str) or not password:
            return auth_error(AuthRejected(422, "Email and password are required."))
        try:
            session = service.login(email.strip(), password)
        except AuthRejected as error:
            return auth_error(error)
        response = JSONResponse({"user": session["user"]})
        set_session_cookies(response, session, settings)
        return response

    @router.post("/signup")
    def signup(payload: dict):
        name, email = payload.get("name"), payload.get("email")
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(email, str)
        ):
            return auth_error(AuthRejected(422, "Name and email are required."))
        # Project-level signup is enabled and may serve other apps. MedTek
        # therefore never creates Auth users through this UI. An owner invites
        # approved users, who activate their accounts through the invite flow.
        return JSONResponse(
            {"message": "MedTek access is invitation-only. Use the invitation email to activate an account."},
            status_code=202,
            headers={"Cache-Control": "no-store"},
        )

    @router.post("/password-recovery")
    def password_recovery(payload: dict):
        email = payload.get("email")
        if not isinstance(email, str) or not email.strip() or len(email) > 320:
            return auth_error(AuthRejected(422, "Enter a valid email address."))
        try:
            service.request_password_recovery(email.strip())
        except AuthRejected as error:
            if error.status == 429:
                return auth_error(error)
            return auth_error(AuthRejected(503, "Password recovery is temporarily unavailable."))
        return JSONResponse(
            {"message": "If this address belongs to an invited MedTek user, a recovery email will be sent."},
            headers={"Cache-Control": "no-store"},
        )

    @router.post("/password-reset")
    def password_reset(payload: dict):
        access_token = payload.get("access_token")
        password = payload.get("password")
        if not isinstance(access_token, str) or not access_token or len(access_token) > 16384:
            return auth_error(AuthRejected(422, "The recovery link is invalid or expired. Request a new one."))
        if not isinstance(password, str) or len(password) < 8 or len(password) > 1024:
            return auth_error(AuthRejected(422, "Use a password with at least 8 characters."))
        try:
            service.complete_password_recovery(access_token, password)
        except AuthRejected as error:
            if error.status == 403:
                return auth_error(error)
            return auth_error(AuthRejected(401, "The recovery link is invalid or expired. Request a new one."))
        return JSONResponse(
            {"message": "Password updated. You can now sign in."},
            headers={"Cache-Control": "no-store"},
        )

    @router.post("/logout", status_code=204)
    def logout(request: Request):
        token = request.cookies.get(settings.access_cookie)
        service.logout(token)
        response = Response(status_code=204)
        clear_session_cookies(response, settings)
        return response

    return router


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, service: SupabaseAuthService):
        super().__init__(app)
        self.service = service

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint):
        path = request.url.path
        settings = self.service.settings
        if request.method == "OPTIONS":
            return await call_next(request)
        if path in {"/healthz", "/readyz", "/api/healthz", "/api/readyz"} and request.method in {"GET", "HEAD"}:
            return await call_next(request)
        if path.startswith("/api/auth/"):
            if request.method not in {"GET", "HEAD"}:
                origin = request.headers.get("origin")
                if origin not in settings.allowed_origins:
                    return JSONResponse({"message": "Request origin is not allowed."}, status_code=403)
            return await call_next(request)

        token = request.cookies.get(settings.access_cookie)
        if not token:
            return JSONResponse(
                {"detail": {"code": "AUTH_REQUIRED", "message": "Authentication required."}},
                status_code=401,
                headers={"Cache-Control": "no-store"},
            )
        refreshed = None
        try:
            claims = await run_in_threadpool(self.service.verify_access, token)
        except ExpiredAccessToken:
            refresh_token = request.cookies.get(settings.refresh_cookie)
            if not refresh_token:
                return JSONResponse({"detail": {"code": "SESSION_EXPIRED", "message": "Session expired."}}, status_code=401)
            try:
                refreshed = await run_in_threadpool(self.service.refresh, refresh_token)
                claims = await run_in_threadpool(self.service.verify_access, refreshed["access_token"])
            except AuthRejected:
                return JSONResponse({"detail": {"code": "SESSION_EXPIRED", "message": "Session expired."}}, status_code=401)
        except AuthRejected:
            return JSONResponse({"detail": {"code": "AUTH_REQUIRED", "message": "Authentication required."}}, status_code=401)

        try:
            user = self.service.user_from_claims(claims)
            if not self.service.is_approved_user_id(user["id"]):
                return JSONResponse({"detail": {"code": "ACCESS_DENIED", "message": "This account is not approved for MedTek access."}}, status_code=403)
        except AuthRejected:
            return JSONResponse({"detail": {"code": "AUTH_REQUIRED", "message": "Authentication required."}}, status_code=401)

        if request.method not in {"GET", "HEAD"}:
            return JSONResponse(
                {"detail": {"code": "READ_ONLY", "message": "This authenticated API is read-only."}},
                status_code=403,
                headers={"Cache-Control": "no-store"},
            )

        request.state.medtek_user = user
        # Storage reads use the same short-lived user JWT under Storage RLS.
        # Never forward it to the browser or include it in logs/responses.
        request.state.medtek_storage_access_token = (
            refreshed["access_token"] if refreshed else token
        )
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        if refreshed:
            set_session_cookies(response, refreshed, settings)
        return response
