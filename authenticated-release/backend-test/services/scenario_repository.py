from contextlib import contextmanager
from pathlib import Path
import hashlib,json,os,re,sqlite3,tempfile
from services.staging_settings import StagingError

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)

def digest(data): return hashlib.sha256(data).hexdigest()

def identity(value): return digest(canonical(value).encode())

def file_digest(path):
    """Hash a stored blob with bounded memory, including large input manifests."""
    hasher=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            hasher.update(chunk)
    return hasher.hexdigest()

class ScenarioRepository:
    def __init__(self,settings): self.settings=settings
    @contextmanager
    def connection(self,write=False):
        self.settings.path(self.settings.database.relative_to(self.settings.root))
        if not self.settings.database.is_file():
            raise StagingError('NOT_INITIALIZED','Initialize the staging catalog explicitly.',503)
        c=sqlite3.connect(self.settings.database.as_uri()+'?mode=rw' if write else self.settings.database.as_uri()+'?mode=ro',uri=True,timeout=15)
        c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
        try:
            if write:c.execute('BEGIN IMMEDIATE')
            yield c
            if write:c.commit()
        except BaseException:
            if write:c.rollback()
            raise
        finally:c.close()
    def put(self,kind,body):
        key=identity(body)
        with self.connection(True) as c:
            old=c.execute('SELECT body FROM documents WHERE kind=? AND id=?',(kind,key)).fetchone()
            if old and old[0]!=canonical(body):raise StagingError('IDENTITY_CONFLICT','Immutable identity conflict.',409)
            c.execute('INSERT OR IGNORE INTO documents VALUES(?,?,?)',(kind,key,canonical(body)))
        return key
    def get(self,kind,key):
        if not re.fullmatch('[a-f0-9]{64}',key):raise StagingError('NOT_FOUND','Unknown evidence identifier.',404)
        with self.connection() as c:r=c.execute('SELECT body FROM documents WHERE kind=? AND id=?',(kind,key)).fetchone()
        if r is None:raise StagingError('NOT_FOUND','Evidence not found.',404)
        b=json.loads(r[0])
        if identity(b)!=key:raise StagingError('CHECKSUM_CHANGED','Catalog evidence checksum changed.',409)
        return b
    def list(self,kind):
        with self.connection() as c:keys=[r[0] for r in c.execute('SELECT id FROM documents WHERE kind=? ORDER BY id',(kind,))]
        return [dict(self.get(kind,k),id=k) for k in keys]
    def blob(self,data):
        key=digest(data);p=self.settings.path('blobs','sha256',key);p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists():
            if p.read_bytes()!=data:raise StagingError('CHECKSUM_CHANGED','Archived artifact changed.',409)
        else:
            # Exclusive atomic publication; no overwrite of content-addressed blobs.
            fd,tmp=tempfile.mkstemp(dir=p.parent)
            try:
                with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                try:os.link(tmp,p)
                except FileExistsError:
                    if p.read_bytes()!=data:raise StagingError('CHECKSUM_CHANGED','Artifact conflict.',409)
            finally:os.unlink(tmp)
        with self.connection(True) as c:c.execute('INSERT OR IGNORE INTO artifacts VALUES(?,?)',(key,len(data)))
        return key
    def artifact(self,key):
        if not re.fullmatch('[a-f0-9]{64}',key):raise StagingError('NOT_FOUND','Unknown artifact.',404)
        with self.connection() as c:r=c.execute('SELECT bytes FROM artifacts WHERE id=?',(key,)).fetchone()
        if r is None:raise StagingError('NOT_FOUND','Unknown artifact.',404)
        p=self.settings.path('blobs','sha256',key)
        if not p.is_file() or p.stat().st_size!=r[0] or file_digest(p)!=key:
            raise StagingError('CHECKSUM_CHANGED','Artifact checksum changed.',409)
        return p
    def snapshot(self,path,expected=None):
        data=self.settings.source(path).read_bytes()
        if expected and digest(data)!=expected:raise StagingError('CHECKSUM_MISMATCH','Source hash does not match selected artifact.')
        return self.blob(data)
