from pathlib import Path
import csv,hashlib,unittest
from tests.staging_support import STAGING
class NoOfficialWritesTests(unittest.TestCase):
    @unittest.skipUnless((STAGING/'evidence/OFFICIAL_BEFORE.csv').is_file(), 'Private original preservation manifest required')
    def test_original_file_hashes_unchanged(self):
        with (STAGING/'evidence/OFFICIAL_BEFORE.csv').open() as f:rows=list(csv.DictReader(f))
        changed=[]
        for r in rows:
            p=Path(r['Path']);h=hashlib.sha256()
            if not p.exists():changed.append(str(p));continue
            with p.open('rb') as f:
                for b in iter(lambda:f.read(2**20),b''):h.update(b)
            if h.hexdigest()!=r['SHA256']:changed.append(str(p))
        self.assertEqual(changed,[])
    def test_no_official_database_module_imported(self):
        import sys
        self.assertNotIn('database.database',sys.modules);self.assertNotIn('api.main',sys.modules)
