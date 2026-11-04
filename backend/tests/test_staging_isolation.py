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
        sym=self.root/'sym';sym.symlink_to(target)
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
