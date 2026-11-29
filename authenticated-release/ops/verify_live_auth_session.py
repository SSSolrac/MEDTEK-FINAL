from __future__ import annotations

import getpass
import hashlib
import http.cookies
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx


BASE = os.getenv("MEDTEK_SESSION_TEST_BASE", "http://127.0.0.1:8033").rstrip("/")
FRONTEND_ORIGIN = os.getenv("MEDTEK_SESSION_TEST_ORIGIN", "http://127.0.0.1:5174").rstrip("/")
EXPECTED_COOKIES = {"medtek_session", "medtek_refresh"}
AUTH_ENV = Path(__file__).resolve().parents[1] / "backend-test" / ".env.auth"
EXPECTED_HASHES = {
    "/api/simulation/runs/latest": "47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1",
    "/api/simulation/runs/1/kpis": "11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819",
    "/api/simulation/runs/1/costs": "69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5",
    "/api/simulation/runs/1/evaluation": "3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b",
    "/api/simulation/runs/1/recommendation": "8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc",
    "/api/simulation/capstone/advisory": "84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a",
}


def approved_ids() -> set[str]:
    for line in AUTH_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("MEDTEK_AUTH_APPROVED_USER_IDS="):
            return {value.strip().lower() for value in line.partition("=")[2].split(",") if value.strip()}
    return set()


def cookie_map(headers: list[str]) -> http.cookies.SimpleCookie:
    parsed = http.cookies.SimpleCookie()
    for value in headers:
        parsed.load(value)
    return parsed


def safe_code(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return "unclassified"
    code = body.get("code") if isinstance(body, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9_]{1,48}", code):
        detail = body.get("detail") if isinstance(body, dict) else None
        code = detail.get("code") if isinstance(detail, dict) else None
    return code if isinstance(code, str) and re.fullmatch(r"[A-Z0-9_]{1,48}", code) else "unclassified"


def report(label: str, ok: bool, detail: str) -> bool:
    print(f"{label}: {'PASS' if ok else 'FAIL'} ({detail})", flush=True)
    return ok


def main() -> int:
    for value in (BASE, FRONTEND_ORIGIN):
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            print("LIVE_SESSION_TEST: BLOCKED (test URLs must be loopback-only)", flush=True)
            return 2

    email = os.getenv("MEDTEK_SESSION_TEST_EMAIL", "").strip() or input("Approved MedTek account email: ").strip()
    password = getpass.getpass("Supabase Auth password (hidden): ")
    if not email or not password:
        print("LIVE_SESSION_TEST: BLOCKED (credentials missing)", flush=True)
        return 2

    failures = 0
    try:
        # Keep a single authenticated session for the entire live acceptance
        # run, including parity. The advisory response may take longer than a
        # normal session check while it verifies the recovered artifact.
        with httpx.Client(base_url=BASE, timeout=180, follow_redirects=False) as client:
            anonymous_me = client.get("/api/auth/me")
            body = anonymous_me.json() if anonymous_me.headers.get("content-type", "").startswith("application/json") else {}
            failures += not report(
                "ANONYMOUS_SESSION",
                anonymous_me.status_code == 200 and body.get("user") is None,
                f"HTTP {anonymous_me.status_code}; no user session",
            )

            anonymous_api = client.get("/api/simulation/runs/latest")
            failures += not report(
                "ANONYMOUS_API",
                anonymous_api.status_code == 401 and safe_code(anonymous_api) == "AUTH_REQUIRED",
                f"HTTP {anonymous_api.status_code}; code={safe_code(anonymous_api)}",
            )

            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": FRONTEND_ORIGIN, "Accept": "application/json"},
            )
            if login.status_code != 200:
                print(f"AUTH_LOGIN: FAIL (HTTP {login.status_code}; code={safe_code(login)}; details suppressed)", flush=True)
                return 1

            login_cookies = cookie_map(login.headers.get_list("set-cookie"))
            cookie_policy_ok = EXPECTED_COOKIES.issubset(login_cookies.keys()) and all(
                login_cookies[name]["httponly"]
                and login_cookies[name]["secure"]
                and login_cookies[name]["samesite"].lower() == "lax"
                and login_cookies[name]["path"] == "/"
                for name in EXPECTED_COOKIES
            )
            failures += not report(
                "AUTH_COOKIE_POLICY",
                cookie_policy_ok,
                "HttpOnly, Secure, SameSite=Lax, path=/",
            )
            if not EXPECTED_COOKIES.issubset(login_cookies.keys()):
                print("LIVE_SESSION_TEST: BLOCKED (expected session cookies missing)", flush=True)
                return 1

            cookie_header = "; ".join(
                f"{name}={login_cookies[name].value}" for name in sorted(EXPECTED_COOKIES)
            )
            session_me = client.get(
                "/api/auth/me",
                headers={"Cookie": cookie_header, "Accept": "application/json"},
            )
            try:
                user = session_me.json().get("user")
            except (ValueError, AttributeError):
                user = None
            approved = isinstance(user, dict) and str(user.get("id", "")).lower() in approved_ids()
            failures += not report(
                "SESSION_IDENTITY",
                session_me.status_code == 200 and approved,
                f"HTTP {session_me.status_code}; approved UUID allowlist match={approved}",
            )

            protected = client.get(
                "/api/simulation/runs/latest",
                headers={"Cookie": cookie_header, "Accept": "application/json"},
            )
            failures += not report(
                "APPROVED_API_ACCESS",
                protected.status_code == 200 and "json" in protected.headers.get("content-type", "").lower(),
                f"HTTP {protected.status_code}",
            )

            parity_passed = 0
            for path, expected in EXPECTED_HASHES.items():
                try:
                    response = client.get(
                        path,
                        headers={"Accept": "application/json", "Cookie": cookie_header},
                    )
                    value = response.json()
                    canonical = json.dumps(
                        value,
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                        allow_nan=False,
                    ).encode("utf-8")
                    actual = hashlib.sha256(canonical).hexdigest()
                    ok = (
                        response.status_code == 200
                        and "json" in response.headers.get("content-type", "").lower()
                        and actual == expected
                    )
                    parity_passed += int(ok)
                    print(
                        f"{path} | HTTP {response.status_code} | SHA-256 {actual} | "
                        f"{'PASS' if ok else 'FAIL'}",
                        flush=True,
                    )
                except (httpx.HTTPError, ValueError, TypeError):
                    print(f"{path} | ERROR response validation | FAIL", flush=True)
            failures += not report(
                "AUTHENTICATED_API_PARITY",
                parity_passed == len(EXPECTED_HASHES),
                f"{parity_passed}/{len(EXPECTED_HASHES)} passed",
            )

            invalid = client.get(
                "/api/simulation/runs/latest",
                headers={"Cookie": "medtek_session=invalid.token.value", "Accept": "application/json"},
            )
            failures += not report(
                "INVALID_SESSION_REJECTED",
                invalid.status_code == 401 and safe_code(invalid) == "AUTH_REQUIRED",
                f"HTTP {invalid.status_code}; code={safe_code(invalid)}",
            )

            csrf = client.post(
                "/api/auth/logout",
                headers={"Cookie": cookie_header, "Origin": "https://attacker.invalid"},
            )
            failures += not report(
                "CSRF_ORIGIN_REJECTED",
                csrf.status_code == 403,
                f"HTTP {csrf.status_code}; no logout was submitted to Auth",
            )

            logout = client.post(
                "/api/auth/logout",
                headers={"Cookie": cookie_header, "Origin": FRONTEND_ORIGIN},
            )
            cleared = cookie_map(logout.headers.get_list("set-cookie"))
            cookies_cleared = EXPECTED_COOKIES.issubset(cleared.keys()) and all(
                cleared[name]["max-age"] == "0" for name in EXPECTED_COOKIES
            )
            failures += not report(
                "LOCAL_LOGOUT",
                logout.status_code == 204 and cookies_cleared,
                f"HTTP {logout.status_code}; current-session cookies cleared; Supabase scope=local configured",
            )

            after_me = client.get("/api/auth/me")
            after_api = client.get("/api/simulation/runs/latest")
            failures += not report(
                "POST_LOGOUT_ACCESS",
                after_me.status_code == 200
                and after_me.json().get("user") is None
                and after_api.status_code == 401
                and safe_code(after_api) == "AUTH_REQUIRED",
                f"me=HTTP {after_me.status_code} anonymous; protected API=HTTP {after_api.status_code}",
            )

        print(f"LIVE_SESSION_TEST: {10 - failures}/10 passed", flush=True)
        return 0 if failures == 0 else 1
    except httpx.HTTPError as error:
        print(f"LIVE_SESSION_TEST: BLOCKED ({type(error).__name__})", flush=True)
        return 2
    finally:
        password = ""


if __name__ == "__main__":
    raise SystemExit(main())
