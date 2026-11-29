from pathlib import Path
import os
from unittest.mock import patch
from tests.staging_support import BaseCase
from services.staging_settings import StagingSettings,StagingError,OFFICIAL_ROOTS,clean_path
class IsolationTests(BaseCase):
    def test_official_and_relative_paths_rejected(self):
        for p in [Path('relative'),OFFICIAL_ROOTS[0]/'backend/data/x.db',OFFICIAL_ROOTS[1]/'state']:
            with self.assertRaises(StagingError):clean_path(p)
    def test_database_escape_symlink_and_hardlink_rejected(self):
        with self.assertRaises(StagingError):StagingSettings(self.root/'state',self.root/'else.db',(self.root/'sources',))
        target=self.root/'state/file';target.write_text('fixture')
        sym=self.root/'sym'
        try:
            sym.symlink_to(target)
        except (OSError, NotImplementedError):
            pass  # Windows may not grant symlink privileges to the test user.
        else:
            with self.assertRaises(StagingError):clean_path(sym)
        hard=self.root/'hard';os.link(target,hard)
        with self.assertRaises(StagingError):clean_path(hard)
    def test_inherited_production_environment_cannot_activate(self):
        with patch.dict(os.environ,{'DATABASE_URL':'sqlite:///'+str(OFFICIAL_ROOTS[0]/'backend/data/medtek_dss.db'),'MEDTEK_ALLOW_PRODUCTION_ACTIVATION':'1'}):
            with self.client() as c:
                self.assertEqual(c.get('/api/staging/v1/health').status_code,200)
                self.assertEqual(c.post('/api/recalculations/workspaces').status_code,404)
                self.assertEqual(c.post('/api/staging/v1/persist').status_code,404)
    def test_get_does_not_initialize_catalog(self):
        from api.staging_main import create_app
        from fastapi.testclient import TestClient
        settings=StagingSettings(self.root/'empty',self.root/'empty/catalog.db',(self.root/'sources',))
        with TestClient(create_app(settings)) as c:self.assertEqual(c.get('/api/staging/v1/health').status_code,503)
        self.assertFalse(settings.database.exists())

    def test_windows_sqlite_url_keeps_drive_absolute(self):
        if os.name != 'nt':
            self.skipTest('Windows SQLite URL parsing only applies on Windows.')
        root=self.root/'staging-state'; database=root/'catalog.db'; sources=self.root/'sources'
        env={
            'MEDTEK_STAGING_ROOT':str(root),
            'MEDTEK_STAGING_DATABASE_URL':'sqlite:////'+database.as_posix(),
            'MEDTEK_SCENARIO_CATALOG':str(database),
            'MEDTEK_STAGING_INPUT_ROOTS':str(sources),
        }
        with patch.dict(os.environ,env,clear=False):
            settings=StagingSettings.from_env()
        self.assertEqual(settings.database,database.resolve())
