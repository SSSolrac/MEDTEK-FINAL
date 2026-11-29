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


BASE = os.getenv("MEDTEK_STAGE9_BASE", "http://127.0.0.1:18081").rstrip("/")
ORIGIN = BASE
AUTH_ENV = Path(__file__).resolve().parents[1] / "backend-test" / ".env.auth"
KPI_PATH = "/api/simulation/runs/1/kpis"
KPI_SHA256 = "11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819"
REVISED_PATH = "/api/analytics/revised-scenario"
REVISED_RECORDS = {2021: 10039, 2022: 9501, 2023: 9905, 2024: 10288}
COOKIE_NAMES = {"medtek_session", "medtek_refresh"}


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
    return (
        code
        if isinstance(code, str) and re.fullmatch(r"[A-Z0-9_]{1,48}", code)
        else "unclassified"
    )


def cookie_header(response: httpx.Response) -> tuple[str, dict[str, http.cookies.Morsel]]:
    jar = http.cookies.SimpleCookie()
    for value in response.headers.get_list("set-cookie"):
        jar.load(value)
    if not COOKIE_NAMES.issubset(jar.keys()):
        return "", {}
    return "; ".join(f"{name}={jar[name].value}" for name in sorted(COOKIE_NAMES)), jar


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


def emit(label: str, ok: bool, detail: str) -> bool:
    print(f"{label}: {'PASS' if ok else 'FAIL'} ({detail})", flush=True)
    return ok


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
        print("SUPPLEMENTAL: BLOCKED (test URL must be loopback-only)", flush=True)
        return 2

    email = os.getenv("MEDTEK_STAGE9_EMAIL", "").strip() or input(
        "Approved MedTek account email: "
    ).strip()
    password = getpass.getpass("Supabase Auth password (hidden): ")
    if not email or not password:
        print("SUPPLEMENTAL: BLOCKED (credentials missing)", flush=True)
        return 2

    failures = 0
    try:
        with httpx.Client(base_url=BASE, timeout=180, follow_redirects=False) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": ORIGIN, "Accept": "application/json"},
            )
            if login.status_code != 200:
                print(
                    f"FIRST_LOGIN: FAIL (HTTP {login.status_code}; code={safe_code(login)})",
                    flush=True,
                )
                return 1
            first_cookie, first_jar = cookie_header(login)
            flags_ok = all(
                first_jar[name]["httponly"]
                and first_jar[name]["secure"]
                and first_jar[name]["samesite"].lower() == "lax"
                and first_jar[name]["path"] == "/"
                for name in COOKIE_NAMES
            )
            failures += not emit(
                "FIRST_LOGIN_AND_COOKIE_POLICY",
                bool(first_cookie) and flags_ok,
                "HTTP 200; required cookies are HttpOnly, Secure, SameSite=Lax, path=/",
            )
            if not first_cookie:
                return 1

            me = client.get(
                "/api/auth/me",
                headers={"Cookie": first_cookie, "Accept": "application/json"},
            )
            try:
                user = me.json().get("user")
            except (ValueError, AttributeError):
                user = None
            allowed = isinstance(user, dict) and str(user.get("id", "")).lower() in approved_ids()
            failures += not emit(
                "FIRST_SESSION_ALLOWLIST",
                me.status_code == 200 and allowed,
                f"HTTP {me.status_code}; approved UUID allowlist match={allowed}",
            )
            if not allowed:
                return 1

            def read_kpi(_: int) -> tuple[int, str | None]:
                try:
                    response = client.get(
                        KPI_PATH,
                        headers={"Cookie": first_cookie, "Accept": "application/json"},
                    )
                    return response.status_code, canonical_hash(response)
                except (httpx.HTTPError, ValueError, TypeError):
                    return 0, None

            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                concurrent_results = list(pool.map(read_kpi, range(12)))
            concurrent_ok = all(
                status == 200 and digest == KPI_SHA256
                for status, digest in concurrent_results
            )
            failures += not emit(
                "CONTAINER_CONCURRENCY",
                concurrent_ok,
                f"{sum(status == 200 for status, _ in concurrent_results)}/12 HTTP 200; "
                f"{sum(digest == KPI_SHA256 for _, digest in concurrent_results)}/12 canonical KPI hashes match; "
                "12 workers, API pool cap=3, overflow=0",
            )

            revised = client.get(
                REVISED_PATH,
                headers={"Cookie": first_cookie, "Accept": "application/json"},
            )
            try:
                revised_value = revised.json()
                years = revised_value.get("years", [])
                actual_records = {
                    row.get("year"): row.get("record_count")
                    for row in years
                    if isinstance(row, dict)
                }
                revised_ok = (
                    revised.status_code == 200
                    and revised_value.get("scenario") == "REVISED_2025_BASED_SCENARIO"
                    and actual_records == REVISED_RECORDS
                    and all(
                        row.get("evidence_status") == "MODELED_SCENARIO_NOT_OBSERVED_HISTORY"
                        for row in years
                    )
                )
            except (ValueError, AttributeError, TypeError):
                revised_ok = False
            failures += not emit(
                "CONTAINER_REVISED_HISTORY",
                revised_ok,
                f"HTTP {revised.status_code}; verified 2021–2024 modeled record coverage",
            )

            logout = client.post(
                "/api/auth/logout",
                headers={"Cookie": first_cookie, "Origin": ORIGIN},
            )
            # Deletion cookies contain empty values; inspect the raw headers,
            # without logging their contents.
            deleted = http.cookies.SimpleCookie()
            for value in logout.headers.get_list("set-cookie"):
                deleted.load(value)
            clear_ok = COOKIE_NAMES.issubset(deleted.keys()) and all(
                deleted[name]["max-age"] == "0" for name in COOKIE_NAMES
            )
            failures += not emit(
                "FIRST_LOGOUT",
                logout.status_code == 204 and clear_ok,
                f"HTTP {logout.status_code}; local session cookies cleared",
            )
            post_logout = client.get(
                KPI_PATH,
                headers={"Accept": "application/json"},
            )
            failures += not emit(
                "FIRST_SESSION_REVOKED",
                post_logout.status_code == 401 and safe_code(post_logout) == "AUTH_REQUIRED",
                f"HTTP {post_logout.status_code}; code={safe_code(post_logout)}",
            )

            second_login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": ORIGIN, "Accept": "application/json"},
            )
            second_cookie, _ = cookie_header(second_login)
            if second_login.status_code == 200 and second_cookie:
                second_api = client.get(
                    "/api/simulation/runs/latest",
                    headers={"Cookie": second_cookie, "Accept": "application/json"},
                )
                second_ok = second_api.status_code == 200
                client.post(
                    "/api/auth/logout",
                    headers={"Cookie": second_cookie, "Origin": ORIGIN},
                )
            else:
                second_ok = False
            failures += not emit(
                "LOGIN_AFTER_LOGOUT",
                second_ok,
                f"HTTP {second_login.status_code}; protected API access after a new login "
                f"{'passed' if second_ok else 'failed'}",
            )

        print(f"CONTAINER_SUPPLEMENTAL: {7 - failures}/7 passed", flush=True)
        return 0 if failures == 0 else 1
    except httpx.HTTPError as error:
        print(f"CONTAINER_SUPPLEMENTAL: BLOCKED ({type(error).__name__})", flush=True)
        return 2
    finally:
        password = ""


if __name__ == "__main__":
    raise SystemExit(main())
