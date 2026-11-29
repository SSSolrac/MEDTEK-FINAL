"""External-only staging configuration. Never imports the production DB module."""
from dataclasses import dataclass
from pathlib import Path
import os

DOWNLOADS = Path.home() / 'Downloads'
OFFICIAL_ROOTS = (DOWNLOADS / 'Medtek_DSS', DOWNLOADS / 'MedTek-FE-main 2', DOWNLOADS / 'MedTek-Staging', DOWNLOADS / 'MedTek-Adviser-Compliance', DOWNLOADS / 'MedTek-Full-System-Integration', DOWNLOADS / 'MedTek-Numerical-Simulation-Readiness', DOWNLOADS / 'MedTek-WhatIf-Simulation', DOWNLOADS / 'MedTek-Governed-Experiment-Adapter', DOWNLOADS / 'MedTek-Simulation-Experiment-Preparation', DOWNLOADS / 'MedTek-Final-Engineering-Release', DOWNLOADS / 'MedTek-Final-Research-Improvements')

class StagingError(ValueError):
    def __init__(self, code, message, status=422, details=None):
        super().__init__(message)
        self.code, self.status, self.details = code, status, details


def clean_path(path, *, within=None):
    p = Path(path).expanduser()
    if not p.is_absolute():
        raise StagingError('UNSAFE_PATH', 'An absolute staging path is required.')
    for part in (p, *p.parents):
        if part.is_symlink():
            raise StagingError('UNSAFE_PATH', 'Symlinks are not supported for staging paths.')
    p = p.resolve()
    if any(p == r or p.is_relative_to(r) for r in OFFICIAL_ROOTS):
        raise StagingError('OFFICIAL_PATH', 'Official repositories cannot be staging destinations.')
    if within is not None and not p.is_relative_to(Path(within).resolve()):
        raise StagingError('UNSAFE_PATH', 'Path escapes its staging root.')
    if p.exists() and p.is_file() and p.stat().st_nlink != 1:
        raise StagingError('UNSAFE_PATH', 'Hard-linked staging files are forbidden.')
    return p

@dataclass(frozen=True)
class StagingSettings:
    root: Path
    database: Path
    input_roots: tuple[Path, ...]
    execution_enabled: bool = False
    max_job_seconds: int = 3600
    max_output_bytes: int = 1024**3
    origins: tuple[str, ...] = ('http://127.0.0.1:5174', 'http://localhost:5174')

    def __post_init__(self):
        root = clean_path(self.root)
        db = clean_path(self.database, within=root)
        if db.suffix != '.db' or not self.input_roots:
            raise StagingError('CONFIGURATION', 'A staging SQLite .db and input allowlist are required.')
        for src in self.input_roots:
            if not Path(src).is_absolute():
                raise StagingError('CONFIGURATION', 'Input allowlist roots must be absolute.')
            if root.is_relative_to(Path(src).resolve()) or Path(src).resolve().is_relative_to(root):
                raise StagingError('CONFIGURATION', 'Read-only input roots and staging state must not overlap.')
        object.__setattr__(self, 'root', root)
        object.__setattr__(self, 'database', db)

    @classmethod
    def from_env(cls):
        required = ['MEDTEK_STAGING_ROOT','MEDTEK_STAGING_DATABASE_URL','MEDTEK_STAGING_INPUT_ROOTS','MEDTEK_SCENARIO_CATALOG']
        if any(not os.getenv(x) for x in required):
            raise StagingError('CONFIGURATION', 'Explicit staging root, database, catalog and input roots are required.')
        url = os.environ['MEDTEK_STAGING_DATABASE_URL']
        if not url.startswith('sqlite:////'):
            raise StagingError('CONFIGURATION', 'Use an absolute SQLite URL.')
        root=Path(os.environ['MEDTEK_STAGING_ROOT'])
        database_path = url[len('sqlite:///'):]
        # An absolute Windows path is serialized as sqlite:////C:/... .
        # The fourth slash is the URL's absolute-path marker, so remove the
        # leading slash before constructing a Windows Path (otherwise it is
        # interpreted as a rooted path on the current drive).
        if (os.name == 'nt' and len(database_path) >= 4 and
                database_path[0] == '/' and database_path[1].isalpha() and
                database_path[2] == ':' and database_path[3] in ('/', '\\')):
            database_path = database_path[1:]
        db=Path(database_path)
        if Path(os.environ['MEDTEK_SCENARIO_CATALOG']) != db:
            raise StagingError('CONFIGURATION', 'Scenario catalog must identify the staging database.')
        return cls(root, db, tuple(Path(x) for x in os.environ['MEDTEK_STAGING_INPUT_ROOTS'].split(os.pathsep)),
                   execution_enabled=False)

    def source(self, path):
        raw=Path(path)
        if not raw.is_absolute() or any(p.is_symlink() for p in (raw,*raw.parents)):
            raise StagingError('SOURCE_PATH', 'Source must be an allowlisted regular file.')
        p=raw.resolve(strict=True)
        if not p.is_file() or not any(p.is_relative_to(r.resolve()) for r in self.input_roots):
            raise StagingError('SOURCE_PATH', 'Source is outside the read-only allowlist.')
        return p

    def path(self, *parts):
        return clean_path(self.root.joinpath(*parts), within=self.root)
