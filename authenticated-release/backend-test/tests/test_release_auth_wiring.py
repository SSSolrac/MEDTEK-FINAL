from pathlib import Path
import tempfile
import unittest

import httpx

from api.auth import AuthMiddleware
from api.release_main import create_app
from fastapi.middleware.cors import CORSMiddleware
from services.staging_settings import StagingSettings
from tests.test_auth_security import AuthFixture


class ReleaseAuthWiringTests(unittest.IsolatedAsyncioTestCase):
    async def test_release_factory_mounts_auth_and_globally_guards_routes(self):
        with tempfile.TemporaryDirectory(prefix="medtek-auth-wiring-") as scratch:
            base = Path(scratch)
            root = base / "state"
            inputs = base / "inputs"
            root.mkdir()
            inputs.mkdir()
            settings = StagingSettings(
                root=root,
                database=root / "scenario.db",
                input_roots=(inputs,),
            )
            fixture = AuthFixture()
            app = create_app(settings=settings, auth_service=fixture.service)
            paths = set()
            for route in app.routes:
                if hasattr(route, "path"):
                    paths.add(route.path)
                nested_router = getattr(route, "original_router", None)
                if nested_router is not None:
                    paths.update(
                        nested.path
                        for nested in nested_router.routes
                        if hasattr(nested, "path")
                    )
            self.assertTrue(
                {
                    "/api/auth/me",
                    "/api/auth/login",
                    "/api/auth/signup",
                    "/api/auth/logout",
                }.issubset(paths)
            )
            self.assertIn("/openapi.json", paths)
            middleware = {entry.cls for entry in app.user_middleware}
            self.assertIn(AuthMiddleware, middleware)
            self.assertIn(CORSMiddleware, middleware)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="https://medtek.test",
            ) as client:
                for path in ("/api/health", "/api/staging/v1/health", "/openapi.json"):
                    response = await client.get(path)
                    self.assertEqual(response.status_code, 401, path)


if __name__ == "__main__":
    unittest.main()
