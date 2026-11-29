from __future__ import annotations

import getpass
import hashlib
import http.cookies
import json
import re
import sys

import httpx


BASE = "http://127.0.0.1:8033"
EXPECTED = {
    "/api/simulation/runs/latest": "47244f7ebc471589d667feb18de10a5cb6c05e75dc0434bdbab501f90f971bf1",
    "/api/simulation/runs/1/kpis": "11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819",
    "/api/simulation/runs/1/costs": "69b5154716e3e11964e266e158333d189610a894b2642fd7bae7c67a329dbbc5",
    "/api/simulation/runs/1/evaluation": "3d09b11805832e8fce2927de74de543a23aa7cb2c09f11757c594a314d0d4a4b",
    "/api/simulation/runs/1/recommendation": "8983858fed8d5f52a604a5ad8a6a6eca0687c37497b0fe3a3e16c1fb0bb773bc",
    "/api/simulation/capstone/advisory": "84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a",
}


def safe_auth_error_code(response: httpx.Response) -> str:
    """Return only a fixed-format diagnostic code from an auth error body."""
    try:
        payload = response.json()
    except ValueError:
        return "unclassified"
    code = payload.get("code") if isinstance(payload, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9_]{1,48}", code):
        return "unclassified"
    return code


def main() -> int:
    email = input("Approved MedTek account email: ").strip()
    password = getpass.getpass("Supabase Auth password (hidden): ")
    if not email or not password:
        print("AUTHENTICATION: BLOCKED (email or password missing)")
        return 2

    try:
        with httpx.Client(base_url=BASE, timeout=180, follow_redirects=False) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": "http://127.0.0.1:5174", "Accept": "application/json"},
            )
            if login.status_code != 200:
                code = safe_auth_error_code(login)
                print(
                    f"AUTHENTICATION: FAIL (HTTP {login.status_code}; "
                    f"code={code}; response details suppressed)"
                )
                return 1

            cookies = http.cookies.SimpleCookie()
            for header in login.headers.get_list("set-cookie"):
                cookies.load(header)
            required_cookies = {"medtek_session", "medtek_refresh"}
            if not required_cookies.issubset(cookies.keys()):
                print("AUTHENTICATION: FAIL (expected session cookies missing)")
                return 1
            if any(
                not morsel["httponly"]
                or not morsel["secure"]
                or morsel["samesite"].lower() != "lax"
                for morsel in cookies.values()
            ):
                print("AUTHENTICATION: FAIL (cookie policy mismatch)")
                return 1

            # The local parity server is loopback-only HTTP. The unit tests
            # separately verify Secure cookie behavior over HTTPS; this explicit
            # local Cookie header keeps tokens in process memory and out of logs.
            cookie_header = "; ".join(
                f"{name}={cookies[name].value}" for name in sorted(required_cookies)
            )
            passed = 0
            for path, expected in EXPECTED.items():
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
                    print(f"{path} | HTTP {response.status_code} | SHA-256 {actual} | {'PASS' if ok else 'FAIL'}")
                    passed += int(ok)
                except Exception as error:
                    print(f"{path} | ERROR {type(error).__name__} | FAIL")
            print(f"AUTHENTICATED_API_PARITY: {passed}/{len(EXPECTED)} passed")
            return 0 if passed == len(EXPECTED) else 1
    except httpx.HTTPError as error:
        print(f"AUTHENTICATED_API_PARITY: BLOCKED ({type(error).__name__})")
        return 2
    finally:
        password = ""


if __name__ == "__main__":
    raise SystemExit(main())
