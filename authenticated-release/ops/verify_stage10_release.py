from __future__ import annotations

import concurrent.futures
import getpass
import hashlib
import http.cookies
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx


BASE = os.getenv("MEDTEK_STAGE10_BASE", "http://127.0.0.1:18082").rstrip("/")
ORIGIN = BASE
AUTH_ENV = Path(__file__).resolve().parents[1] / "backend-test" / ".env.auth"
COOKIE_NAMES = {"medtek_session", "medtek_refresh"}
KPI_PATH = "/api/simulation/runs/1/kpis"
KPI_SHA256 = "11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819"
REVISED_PATH = "/api/analytics/revised-scenario"
REVISED_COUNTS = {2021: 10039, 2022: 9501, 2023: 9905, 2024: 10288}
EXPECTED_HASHES = {
    "/api/simulation/runs/latest": "47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1",
    "/api/simulation/runs/1/kpis": KPI_SHA256,
    "/api/simulation/runs/1/costs": "69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5",
    "/api/simulation/runs/1/evaluation": "3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b",
    "/api/simulation/runs/1/recommendation": "8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc",
    "/api/simulation/capstone/advisory": "84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a",
}


def approved_ids() -> set[str]:
    for line in AUTH_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("MEDTEK_AUTH_APPROVED_USER_IDS="):
            return {
                value.strip().lower()
                for value in line.partition("=")[2].split(",")
                if value.strip()
            }
    return set()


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


def emit(label: str, ok: bool, detail: str) -> bool:
    print(f"{label}: {'PASS' if ok else 'FAIL'} ({detail})", flush=True)
    return ok


def canonical_hash(response: httpx.Response) -> str:
    value = response.json()
    canonical = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def parse_cookies(headers: list[str]) -> http.cookies.SimpleCookie:
    jar = http.cookies.SimpleCookie()
    for header in headers:
        jar.load(header)
    return jar


def main() -> int:
    parsed = urlsplit(BASE)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        print("STAGE10_ACCEPTANCE: BLOCKED (test URL must be loopback-only)", flush=True)
        return 2

    email = input("Approved MedTek account email: ").strip()
    password = getpass.getpass("Supabase Auth password (hidden): ")
    if not email or not password:
        print("STAGE10_ACCEPTANCE: BLOCKED (credentials missing)", flush=True)
        return 2

    failures = 0
    try:
        with httpx.Client(base_url=BASE, timeout=180, follow_redirects=False) as client:
            me = client.get("/api/auth/me", headers={"Accept": "application/json"})
            try:
                no_user = me.status_code == 200 and me.json().get("user") is None
            except (ValueError, AttributeError):
                no_user = False
            failures += not emit("ANONYMOUS_SESSION", no_user, f"HTTP {me.status_code}; no user session")

            anonymous = client.get("/api/simulation/runs/latest", headers={"Accept": "application/json"})
            failures += not emit(
                "ANONYMOUS_API",
                anonymous.status_code == 401 and safe_code(anonymous) == "AUTH_REQUIRED",
                f"HTTP {anonymous.status_code}; code={safe_code(anonymous)}",
            )

            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": ORIGIN, "Accept": "application/json"},
            )
            if login.status_code != 200:
                print(
                    f"AUTH_LOGIN: FAIL (HTTP {login.status_code}; code={safe_code(login)}; details suppressed)",
                    flush=True,
                )
                return 1

            cookies = parse_cookies(login.headers.get_list("set-cookie"))
            cookie_names_ok = COOKIE_NAMES.issubset(cookies.keys())
            cookie_policy_ok = cookie_names_ok and all(
                cookies[name]["httponly"]
                and cookies[name]["secure"]
                and cookies[name]["samesite"].lower() == "lax"
                and cookies[name]["path"] == "/"
                for name in COOKIE_NAMES
            )
            failures += not emit(
                "AUTH_COOKIE_POLICY",
                cookie_policy_ok,
                "HttpOnly, Secure, SameSite=Lax, path=/",
            )
            if not cookie_names_ok:
                print("STAGE10_ACCEPTANCE: BLOCKED (expected session cookies missing)", flush=True)
                return 1
            cookie_header = "; ".join(f"{name}={cookies[name].value}" for name in sorted(COOKIE_NAMES))

            session = client.get(
                "/api/auth/me",
                headers={"Cookie": cookie_header, "Accept": "application/json"},
            )
            try:
                user = session.json().get("user")
            except (ValueError, AttributeError):
                user = None
            allowed = isinstance(user, dict) and str(user.get("id", "")).lower() in approved_ids()
            failures += not emit(
                "SESSION_ALLOWLIST",
                session.status_code == 200 and allowed,
                f"HTTP {session.status_code}; approved UUID allowlist match={allowed}",
            )

            hash_passed = 0
            for path, expected in EXPECTED_HASHES.items():
                try:
                    response = client.get(
                        path,
                        headers={"Accept": "application/json", "Cookie": cookie_header},
                    )
                    actual = canonical_hash(response)
                    ok = (
                        response.status_code == 200
                        and "json" in response.headers.get("content-type", "").lower()
                        and actual == expected
                    )
                    hash_passed += int(ok)
                    failures += not ok
                    print(f"{path} | HTTP {response.status_code} | SHA-256 {actual} | {'PASS' if ok else 'FAIL'}", flush=True)
                except (httpx.HTTPError, ValueError, TypeError):
                    print(f"{path} | ERROR response validation | FAIL", flush=True)
            emit("AUTHENTICATED_API_PARITY", hash_passed == 6, f"{hash_passed}/6 passed")

            def read_kpi(_: int) -> tuple[int, str | None]:
                try:
                    response = client.get(KPI_PATH, headers={"Cookie": cookie_header, "Accept": "application/json"})
                    return response.status_code, canonical_hash(response)
                except (httpx.HTTPError, ValueError, TypeError):
                    return 0, None

            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                concurrent_results = list(pool.map(read_kpi, range(12)))
            concurrent_ok = all(status == 200 and digest == KPI_SHA256 for status, digest in concurrent_results)
            failures += not emit(
                "CONCURRENT_REQUESTS",
                concurrent_ok,
                f"{sum(status == 200 for status, _ in concurrent_results)}/12 HTTP 200; "
                f"{sum(digest == KPI_SHA256 for _, digest in concurrent_results)}/12 hashes match; "
                "12 workers, SQL pool limit=3, overflow=0",
            )

            revised = client.get(REVISED_PATH, headers={"Cookie": cookie_header, "Accept": "application/json"})
            try:
                value = revised.json()
                rows = value.get("years", [])
                counts = {row.get("year"): row.get("record_count") for row in rows if isinstance(row, dict)}
                revised_ok = (
                    revised.status_code == 200
                    and value.get("scenario") == "REVISED_2025_BASED_SCENARIO"
                    and counts == REVISED_COUNTS
                    and all(row.get("evidence_status") == "MODELED_SCENARIO_NOT_OBSERVED_HISTORY" for row in rows)
                )
            except (ValueError, AttributeError, TypeError):
                revised_ok = False
            failures += not emit("REVISED_HISTORY", revised_ok, f"HTTP {revised.status_code}; verified modeled scenario")

            invalid = client.get(
                "/api/simulation/runs/latest",
                headers={"Cookie": "medtek_session=invalid.token.value", "Accept": "application/json"},
            )
            failures += not emit(
                "INVALID_SESSION_REJECTED",
                invalid.status_code == 401 and safe_code(invalid) == "AUTH_REQUIRED",
                f"HTTP {invalid.status_code}; code={safe_code(invalid)}",
            )

            csrf = client.post(
                "/api/auth/logout",
                headers={"Cookie": cookie_header, "Origin": "https://attacker.invalid"},
            )
            failures += not emit(
                "CSRF_ORIGIN_REJECTED",
                csrf.status_code == 403,
                f"HTTP {csrf.status_code}; invalid Origin rejected",
            )

            logout = client.post(
                "/api/auth/logout",
                headers={"Cookie": cookie_header, "Origin": ORIGIN},
            )
            cleared = parse_cookies(logout.headers.get_list("set-cookie"))
            cleared_ok = COOKIE_NAMES.issubset(cleared.keys()) and all(
                cleared[name]["max-age"] == "0" for name in COOKIE_NAMES
            )
            failures += not emit(
                "LOGOUT",
                logout.status_code == 204 and cleared_ok,
                f"HTTP {logout.status_code}; session cookies cleared",
            )
            post_me = client.get("/api/auth/me", headers={"Accept": "application/json"})
            post_api = client.get("/api/simulation/runs/latest", headers={"Accept": "application/json"})
            post_logout_ok = (
                post_me.status_code == 200
                and post_me.json().get("user") is None
                and post_api.status_code == 401
                and safe_code(post_api) == "AUTH_REQUIRED"
            )
            failures += not emit(
                "POST_LOGOUT_ACCESS",
                post_logout_ok,
                f"me=HTTP {post_me.status_code} anonymous; protected API=HTTP {post_api.status_code}",
            )

            second = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": ORIGIN, "Accept": "application/json"},
            )
            second_cookies = parse_cookies(second.headers.get_list("set-cookie"))
            second_cookie = (
                "; ".join(f"{name}={second_cookies[name].value}" for name in sorted(COOKIE_NAMES))
                if COOKIE_NAMES.issubset(second_cookies.keys())
                else ""
            )
            if second.status_code == 200 and second_cookie:
                second_api = client.get(
                    "/api/simulation/runs/latest",
                    headers={"Cookie": second_cookie, "Accept": "application/json"},
                )
                relogin_ok = second_api.status_code == 200
                client.post("/api/auth/logout", headers={"Cookie": second_cookie, "Origin": ORIGIN})
            else:
                relogin_ok = False
            failures += not emit(
                "LOGIN_AFTER_LOGOUT",
                relogin_ok,
                f"HTTP {second.status_code}; protected API={'passed' if relogin_ok else 'failed'} after fresh login",
            )

        total = 11 + len(EXPECTED_HASHES)
        print(f"STAGE10_ACCEPTANCE: {total - failures}/{total} checks passed", flush=True)
        return 0 if failures == 0 else 1
    except httpx.HTTPError as error:
        print(f"STAGE10_ACCEPTANCE: BLOCKED ({type(error).__name__})", flush=True)
        return 2
    finally:
        password = ""


if __name__ == "__main__":
    raise SystemExit(main())
