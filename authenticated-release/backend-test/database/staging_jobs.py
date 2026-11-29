"""Durable, single-worker claims and explicit attempt recovery."""
import json,time
from services.staging_settings import StagingError

class JobStore:
    def __init__(self,repo):self.repo=repo
    def get(self,key):
        with self.repo.connection() as c:r=c.execute('SELECT * FROM jobs WHERE id=?',(key,)).fetchone()
        if r is None:raise StagingError('JOB_NOT_FOUND','Job not found.',404)
        d=dict(r);d['request']=json.loads(d['request']);return d
    def claim(self):
        with self.repo.connection(True) as c:
            if c.execute("SELECT 1 FROM jobs WHERE status='RUNNING'").fetchone():return None
            r=c.execute("SELECT id FROM jobs WHERE status='QUEUED' ORDER BY created,id LIMIT 1").fetchone()
            if not r:return None
            c.execute("UPDATE jobs SET status='RUNNING',heartbeat=? WHERE id=? AND status='QUEUED'",(time.time(),r[0]))
        return self.get(r[0])
    def heartbeat(self,key):
        with self.repo.connection(True) as c:
            c.execute("UPDATE jobs SET heartbeat=? WHERE id=? AND status='RUNNING'",(time.time(),key))
    def recover(self,older_than):
        with self.repo.connection(True) as c:
            r=c.execute("UPDATE jobs SET status='INTERRUPTED',error='WORKER_HEARTBEAT_EXPIRED' WHERE status='RUNNING' AND heartbeat<?",(older_than,))
            return r.rowcount
    def retry(self,key):
        with self.repo.connection(True) as c:
            r=c.execute('SELECT status FROM jobs WHERE id=?',(key,)).fetchone()
            if not r:raise StagingError('JOB_NOT_FOUND','Job not found.',404)
            if r[0] not in {'FAILED','INTERRUPTED'}:raise StagingError('JOB_STATE','Only failed/interrupted jobs may retry.',409)
            c.execute("UPDATE jobs SET status='QUEUED',attempt=attempt+1,error=NULL,result_id=NULL,heartbeat=NULL WHERE id=?",(key,))
        return self.get(key)
