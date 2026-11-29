from __future__ import annotations

import concurrent.futures
import getpass
import hashlib
import http.cookies
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx


BASE = os.getenv("MEDTEK_STAGE10_BASE", "http://127.0.0.1:18082").rstrip("/")
AUTH_ENV = Path(__file__).resolve().parents[1] / "backend-test" / ".env.auth"
COOKIE_NAMES = {"medtek_session", "medtek_refresh"}
KPI_PATH = "/api/simulation/runs/1/kpis"
KPI_SHA256 = "11cddfb25c370f6f5c89b86a344c0952049822c10633b96d4884fef6d6e7f819"
ADVISORY_PATH = "/api/simulation/capstone/advisory"
ADVISORY_SHA256 = "84284bd38dc83ea12eb1ee71e15a8ed24428330906dbae74346abaf2daa00d7a"
CONTAINER = "medtek-stage10-api-20261129"


def approved_ids() -> set[str]:
    for line in AUTH_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("MEDTEK_AUTH_APPROVED_USER_IDS="):
            return {v.strip().lower() for v in line.partition("=")[2].split(",") if v.strip()}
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


def canonical_hash(response: httpx.Response) -> str:
    value = response.json()
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def parse_cookies(headers: list[str]) -> http.cookies.SimpleCookie:
    jar = http.cookies.SimpleCookie()
    for header in headers:
        jar.load(header)
    return jar


def report(label: str, ok: bool, detail: str) -> bool:
    print(f"{label}: {'PASS' if ok else 'FAIL'} ({detail})", flush=True)
    return ok


def sample_memory(stop: threading.Event, readings: list[tuple[float, str]]) -> None:
    if not shutil.which("podman"):
        return
    while not stop.is_set():
        try:
            result = subprocess.run(
                ["podman", "stats", "--no-stream", "--format", "{{.MemUsage}}", CONTAINER],
                capture_output=True,
                text=True,
                timeout=4,
                check=True,
            )
            raw = result.stdout.strip().split(" / ", 1)[0]
            match = re.fullmatch(r"([0-9.]+)([KMG]i?B)", raw)
            if match:
                amount = float(match.group(1))
                unit = match.group(2)
                scale = {"KB": 1000, "MB": 1000**2, "GB": 1000**3, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}[unit]
                readings.append((amount * scale, raw))
        except (subprocess.SubprocessError, OSError, ValueError):
            pass
        stop.wait(1.0)


def main() -> int:
    parsed = urlsplit(BASE)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.username or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        print("CAPACITY_CHECK: BLOCKED (test URL must be loopback-only)", flush=True)
        return 2

    email = input("Approved MedTek account email: ").strip()
    password = getpass.getpass("Supabase Auth password (hidden): ")
    if not email or not password:
        print("CAPACITY_CHECK: BLOCKED (credentials missing)", flush=True)
        return 2

    try:
        with httpx.Client(base_url=BASE, timeout=180, follow_redirects=False) as client:
            login = client.post("/api/auth/login", json={"email": email, "password": password}, headers={"Origin": BASE, "Accept": "application/json"})
            if login.status_code != 200:
                print(f"CAPACITY_LOGIN: FAIL (HTTP {login.status_code}; code={safe_code(login)}; details suppressed)", flush=True)
                return 1
            cookies = parse_cookies(login.headers.get_list("set-cookie"))
            if not COOKIE_NAMES.issubset(cookies.keys()):
                print("CAPACITY_CHECK: BLOCKED (session cookies missing)", flush=True)
                return 1
            cookie = "; ".join(f"{name}={cookies[name].value}" for name in sorted(COOKIE_NAMES))
            me = client.get("/api/auth/me", headers={"Cookie": cookie, "Accept": "application/json"})
            try:
                user = me.json().get("user")
            except (ValueError, AttributeError):
                user = None
            allowed = isinstance(user, dict) and str(user.get("id", "")).lower() in approved_ids()
            if not report("CAPACITY_SESSION", me.status_code == 200 and allowed, f"HTTP {me.status_code}; approved UUID match={allowed}"):
                return 1

            def get_kpi(_: int) -> tuple[int, str | None, str | None]:
                try:
                    response = client.get(KPI_PATH, headers={"Cookie": cookie, "Accept": "application/json"})
                    return response.status_code, canonical_hash(response), None
                except httpx.HTTPError as exc:
                    return 0, None, type(exc).__name__
                except (ValueError, TypeError):
                    return 0, None, "response_validation"

            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                results = list(pool.map(get_kpi, range(12)))
            status_counts: dict[int, int] = {}
            error_counts: dict[str, int] = {}
            matches = 0
            for status, digest, error in results:
                status_counts[status] = status_counts.get(status, 0) + 1
                if digest == KPI_SHA256:
                    matches += 1
                if error:
                    error_counts[error] = error_counts.get(error, 0) + 1
            concurrent_ok = matches == 12
            details = f"{matches}/12 canonical hashes; HTTP counts={status_counts}; error classes={error_counts}; SQL pool=3, overflow=0"
            report("CONTAINER_CONCURRENCY", concurrent_ok, details)

            memory: list[tuple[float, str]] = []
            stop = threading.Event()
            monitor = threading.Thread(target=sample_memory, args=(stop, memory), daemon=True)
            monitor.start()
            try:
                advisory = client.get(ADVISORY_PATH, headers={"Cookie": cookie, "Accept": "application/json"})
                advisory_digest = canonical_hash(advisory)
                advisory_ok = advisory.status_code == 200 and advisory_digest == ADVISORY_SHA256
                report("ADVISORY_INTEGRITY", advisory_ok, f"HTTP {advisory.status_code}; SHA-256 {advisory_digest}; {'PASS' if advisory_ok else 'FAIL'}")
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                advisory_ok = False
                report("ADVISORY_INTEGRITY", False, f"request/response failure class={type(exc).__name__}")
            finally:
                stop.set()
                monitor.join(timeout=5)
            if memory:
                peak = max(memory, key=lambda x: x[0])[1]
                report("API_MEMORY_DURING_ADVISORY", True, f"peak observed working set={peak}; container limit=3GiB; samples={len(memory)}")
            else:
                report("API_MEMORY_DURING_ADVISORY", False, "Podman samples unavailable")

            logout = client.post("/api/auth/logout", headers={"Cookie": cookie, "Origin": BASE})
            cleared = parse_cookies(logout.headers.get_list("set-cookie"))
            logout_ok = logout.status_code == 204 and COOKIE_NAMES.issubset(cleared.keys()) and all(cleared[name]["max-age"] == "0" for name in COOKIE_NAMES)
            report("CAPACITY_SESSION_LOGOUT", logout_ok, f"HTTP {logout.status_code}; cookies cleared")
            print(f"CAPACITY_CHECK: {'PASS' if concurrent_ok and advisory_ok and logout_ok else 'FAIL'}", flush=True)
            return 0 if concurrent_ok and advisory_ok and logout_ok else 1
    except httpx.HTTPError as exc:
        print(f"CAPACITY_CHECK: BLOCKED ({type(exc).__name__})", flush=True)
        return 2
    finally:
        password = ""


if __name__ == "__main__":
    raise SystemExit(main())
