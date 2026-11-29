from __future__ import annotations

import getpass
import http.cookies
import math
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx


BASE = os.getenv("MEDTEK_REVISED_TEST_BASE", "http://127.0.0.1:8033").rstrip("/")
ORIGIN = os.getenv("MEDTEK_REVISED_TEST_ORIGIN", "http://127.0.0.1:5174").rstrip("/")
AUTH_ENV = Path(__file__).resolve().parents[1] / "backend-test" / ".env.auth"
ROUTE = "/api/analytics/revised-scenario"


def safe_code(response: httpx.Response) -> str:
    try:
        value = response.json()
    except ValueError:
        return "unclassified"
    code = value.get("code") if isinstance(value, dict) else None
    if not isinstance(code, str) and isinstance(value, dict):
        detail = value.get("detail")
        code = detail.get("code") if isinstance(detail, dict) else None
    return code if isinstance(code, str) and re.fullmatch(r"[A-Z0-9_]{1,48}", code) else "unclassified"


def loopback_http(value: str) -> bool:
    parsed = urlsplit(value)
    return (
        parsed.scheme == "http"
        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        and not parsed.username
        and not parsed.password
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
    )


def approved_ids() -> set[str]:
    for line in AUTH_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("MEDTEK_AUTH_APPROVED_USER_IDS="):
            return {item.strip().lower() for item in line.partition("=")[2].split(",") if item.strip()}
    return set()


def cookies(response: httpx.Response) -> tuple[http.cookies.SimpleCookie, str]:
    parsed = http.cookies.SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        parsed.load(header)
    names = {"medtek_session", "medtek_refresh"}
    header = "; ".join(f"{name}={parsed[name].value}" for name in sorted(names) if name in parsed)
    return parsed, header


def main() -> int:
    if not loopback_http(BASE) or not loopback_http(ORIGIN):
        print("REVISED_HISTORY_LIVE: BLOCKED (test URLs must be loopback-only)", flush=True)
        return 2

    email = os.getenv("MEDTEK_REVISED_TEST_EMAIL", "").strip() or input("Approved MedTek account email: ").strip()
    password = getpass.getpass("Supabase Auth password (hidden): ")
    if not email or not password:
        print("REVISED_HISTORY_LIVE: BLOCKED (credentials missing)", flush=True)
        return 2

    with httpx.Client(base_url=BASE, timeout=90, follow_redirects=False) as client:
        login = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
            headers={"Origin": ORIGIN, "Accept": "application/json"},
        )
        password = ""
        if login.status_code != 200:
            print(f"REVISED_HISTORY_LOGIN: FAIL (HTTP {login.status_code}; code={safe_code(login)}; details suppressed)", flush=True)
            return 1

        parsed, cookie_header = cookies(login)
        expected_cookies = {"medtek_session", "medtek_refresh"}
        if not expected_cookies.issubset(parsed.keys()):
            print("REVISED_HISTORY_LIVE: FAIL (session cookies missing)", flush=True)
            return 1

        session = client.get("/api/auth/me", headers={"Cookie": cookie_header, "Accept": "application/json"})
        try:
            user = session.json().get("user")
        except (ValueError, AttributeError):
            user = None
        approved = isinstance(user, dict) and str(user.get("id", "")).lower() in approved_ids()
        print(f"REVISED_HISTORY_SESSION: {'PASS' if session.status_code == 200 and approved else 'FAIL'} (HTTP {session.status_code}; approved UUID allowlist match={approved})", flush=True)
        if session.status_code != 200 or not approved:
            return 1

        response = client.get(ROUTE, headers={"Cookie": cookie_header, "Accept": "application/json"})
        valid = False
        try:
            payload = response.json()
            years = payload.get("years") if isinstance(payload, dict) else None
            valid = (
                isinstance(payload, dict)
                and payload.get("scenario") == "REVISED_2025_BASED_SCENARIO"
                and payload.get("source_file") == "Sales_SKU_Week_Scenarios.csv"
                and isinstance(years, list)
                and [row.get("year") for row in years] == [2021, 2022, 2023, 2024]
                and all(
                    isinstance(row.get("quantity"), (int, float))
                    and math.isfinite(row["quantity"])
                    and row["quantity"] >= 0
                    and isinstance(row.get("record_count"), int)
                    and row["record_count"] > 0
                    and row.get("evidence_status") == "MODELED_SCENARIO_NOT_OBSERVED_HISTORY"
                    for row in years
                )
                and isinstance(payload.get("limitations"), list)
                and any("not observed historical sales" in item for item in payload["limitations"] if isinstance(item, str))
            )
        except (ValueError, TypeError, AttributeError):
            payload = None

        print(f"REVISED_HISTORY_ROUTE: {'PASS' if response.status_code == 200 and valid else 'FAIL'} (HTTP {response.status_code}; {safe_code(response) if response.status_code != 200 else 'scenario schema and provenance verified'})", flush=True)

        logout = client.post("/api/auth/logout", headers={"Cookie": cookie_header, "Origin": ORIGIN})
        cleared, _ = cookies(logout)
        logout_ok = logout.status_code == 204 and expected_cookies.issubset(cleared.keys()) and all(cleared[name]["max-age"] == "0" for name in expected_cookies)
        print(f"REVISED_HISTORY_LOGOUT: {'PASS' if logout_ok else 'FAIL'} (HTTP {logout.status_code}; local session cookies cleared={logout_ok})", flush=True)
        print(f"REVISED_HISTORY_LIVE: {'PASS' if response.status_code == 200 and valid and logout_ok else 'FAIL'}", flush=True)
        return 0 if response.status_code == 200 and valid and logout_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
