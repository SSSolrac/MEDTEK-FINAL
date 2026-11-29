"""Portable container entry point for the authenticated read-only API."""
from __future__ import annotations

import ipaddress
import os
from pathlib import Path

import uvicorn


def configured_bind() -> tuple[str, int]:
    host = os.getenv("MEDTEK_API_HOST", "0.0.0.0").strip()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        raise RuntimeError("MEDTEK_API_HOST must be an IP address.") from None
    raw_port = os.getenv("MEDTEK_API_PORT", "8000").strip()
    if not raw_port.isdecimal() or not 1 <= int(raw_port) <= 65535:
        raise RuntimeError("MEDTEK_API_PORT must be an integer from 1 through 65535.")
    return host, int(raw_port)


def main() -> None:
    host, port = configured_bind()
    uvicorn.run(
        "medtek_authenticated_postgres_api:create_app",
        factory=True,
        app_dir=str(Path(__file__).resolve().parent),
        host=host,
        port=port,
        access_log=False,
    )


if __name__ == "__main__":
    main()
