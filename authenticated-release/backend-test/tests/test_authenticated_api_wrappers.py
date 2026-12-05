from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI

from api.auth import AuthMiddleware
from tests.test_auth_security import AuthFixture


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class AuthenticatedWrapperTests(unittest.TestCase):
    def test_database_password_file_is_read_without_logging_and_rejects_ambiguity(self):
        module = load_script("medtek_postgres_test_api")
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            secret = Path(directory) / "pgpassword"
            secret.write_bytes(b"offline-test-password\r\n")
            self.assertEqual(
                module._database_password({"PGPASSWORD_FILE": str(secret)}),
                "offline-test-password",
            )
            with self.assertRaisesRegex(RuntimeError, "only one"):
                module._database_password(
                    {
                        "PGPASSWORD": "offline-test-password",
                        "PGPASSWORD_FILE": str(secret),
                    }
                )
            with self.assertRaisesRegex(RuntimeError, "readable regular file"):
                module._database_password(
                    {"PGPASSWORD_FILE": str(Path(directory) / "missing")}
                )

    def test_postgres_api_mounts_read_only_revised_history_route(self):
        from fastapi.testclient import TestClient

        module = load_script("medtek_postgres_test_api")
        safe_env = {
            "PGHOST": "localhost",
            "PGPORT": "5432",
            "PGDATABASE": "postgres",
            "PGUSER": "medtek_dss_readonly.test",
            "PGPASSWORD": "test-only-unused",
            "PGSSLROOTCERT": "/etc/ssl/certs/ca-certificates.crt",
        }
        with patch.dict(os.environ, safe_env):
            app = module.create_app()
        response = TestClient(app).get("/api/analytics/revised-scenario")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["year"] for row in response.json()["years"]],
            [2021, 2022, 2023, 2024],
        )

    def test_postgres_pool_cannot_overflow_supabase_role_connection_cap(self):
        module = load_script("medtek_postgres_test_api")
        safe_env = {
            "PGHOST": "localhost",
            "PGPORT": "5432",
            "PGDATABASE": "postgres",
            "PGUSER": "medtek_dss_readonly.test",
            "PGPASSWORD": "test-only-unused",
            "PGSSLROOTCERT": "/etc/ssl/certs/ca-certificates.crt",
        }
        real_create_engine = module.create_engine
        engines = []

        def capture_engine(*args, **kwargs):
            engines.append(real_create_engine(*args, **kwargs))
            return engines[-1]

        with patch.dict(os.environ, safe_env), patch.object(
            module, "create_engine", side_effect=capture_engine
        ):
            app = module.create_app()
        engine = engines[0]
        self.assertEqual(engine.pool.size(), 3)
        self.assertEqual(engine.pool._max_overflow, 0)
        self.assertEqual(engine.pool._timeout, 30)
        engine.dispose()

    def test_postgres_api_rejects_non_verifying_tls_mode(self):
        module = load_script("medtek_postgres_test_api")
        safe_env = {
            "PGHOST": "localhost",
            "PGPORT": "5432",
            "PGDATABASE": "postgres",
            "PGUSER": "medtek_dss_readonly.test",
            "PGPASSWORD": "test-only-unused",
            "PGSSLROOTCERT": "/etc/ssl/certs/ca-certificates.crt",
            "PGSSLMODE": "require",
        }
        with patch.dict(os.environ, safe_env):
            with self.assertRaisesRegex(RuntimeError, "verify-full"):
                module.create_app()

    def test_revised_history_route_is_protected_by_auth_wrapper(self):
        from fastapi.testclient import TestClient

        from api.routes.revised_history import router

        module = load_script("medtek_authenticated_postgres_api")
        fixture = AuthFixture()
        research_app = FastAPI()
        research_app.state.db_engine = SimpleNamespace(dispose=lambda: None)
        research_app.include_router(router)
        with (
            patch.object(module, "create_research_app", return_value=research_app),
            patch.object(module.AuthSettings, "from_env", return_value=fixture.service.settings),
        ):
            app = module.create_app()
        response = TestClient(app).get("/api/analytics/revised-scenario")
        self.assertEqual(response.status_code, 401)

    def test_staging_wrapper_adds_auth_middleware(self):
        module = load_script("medtek_authenticated_staging_api")
        fixture = AuthFixture()
        with (
            patch.object(module, "create_staging_app", return_value=FastAPI()),
            patch.object(module.AuthSettings, "from_env", return_value=fixture.service.settings),
        ):
            app = module.create_app()
        self.assertIn(AuthMiddleware, {entry.cls for entry in app.user_middleware})
        paths = {
            route.path
            for entry in app.routes
            for route in getattr(getattr(entry, "original_router", None), "routes", ())
            if hasattr(route, "path")
        }
        self.assertIn("/api/auth/login", paths)

    def test_revised_history_wrapper_fails_closed_without_original_source(self):
        module = load_script("medtek_authenticated_revised_history_api")
        with patch.object(module.revised_history, "SOURCE_FILE", ROOT / "missing-original.csv"):
            with self.assertRaisesRegex(RuntimeError, "Original revised-history source"):
                module.create_app()

    def test_request_timing_headers_are_sanitized_and_present_on_public_health(self):
        from fastapi.testclient import TestClient

        module = load_script("medtek_authenticated_postgres_api")
        fixture = AuthFixture()
        research_app = FastAPI()
        research_app.state.db_engine = SimpleNamespace(dispose=lambda: None)
        with (
            patch.object(module, "create_research_app", return_value=research_app),
            patch.object(module.AuthSettings, "from_env", return_value=fixture.service.settings),
        ):
            app = module.create_app()

        response = TestClient(app).get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertRegex(response.headers["x-request-id"], r"^[0-9a-f]{16}$")
        self.assertRegex(response.headers["server-timing"], r"^app;dur=\d+\.\d$")


if __name__ == "__main__":
    unittest.main()
