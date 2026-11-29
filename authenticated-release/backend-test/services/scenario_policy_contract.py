"""D13: immutable interpretation of existing references, never a policy refit."""
from pathlib import Path
import json
from services.scenario_repository import canonical,identity
from services.staging_settings import StagingError
CONFIG=Path(__file__).resolve().parents[1]/'config/staging_reference_manifest.json'

class ScenarioPolicyContract:
    def __init__(self,repo):self.repo=repo
    def create(self,package_id,mode='FIXED_EXISTING',revision=1,parent_policy_id=None):
        if mode!='FIXED_EXISTING' or type(revision) is not int or revision<1:
            raise StagingError('POLICY_MODE','Only explicit fixed existing references are supported.')
        p=self.repo.get('package',package_id);config=json.loads(CONFIG.read_text())
        if identity(p['references'])!=p['reference_bundle_id']:
            raise StagingError('REFERENCE_IDENTITY','Reference bundle identity mismatch.',409)
        for value in p['references'].values():self.repo.artifact(value)
        if revision>1:
            if not parent_policy_id:raise StagingError('POLICY_PARENT','A new revision requires its immutable parent.')
            parent=self.get(parent_policy_id)
            if parent['package_id']!=package_id or parent['revision']!=revision-1:raise StagingError('POLICY_PARENT','Policy revision does not extend this package.',409)
        elif parent_policy_id:raise StagingError('POLICY_PARENT','First revision has no parent.')
        body={'schema_version':1,'package_id':package_id,'mode':mode,'revision':revision,'parent_policy_id':parent_policy_id,
              'reference_bundle_id':p['reference_bundle_id'],'references':p['references'],'interpretation':config,
              'configuration_sha256':identity(config),'policy_version':config['rule_version'],'status':'PENDING_APPROVAL',
              'missing_reference_roles':sorted(set(config['required_roles'])-set(p['references'])),'recalculation_performed':False}
        key=identity(body)
        with self.repo.connection(True) as c:
            existing=c.execute("SELECT id,body FROM documents WHERE kind='policy'").fetchall()
            for r in existing:
                old=json.loads(r['body'])
                if old['package_id']==package_id and old['revision']==revision and r['id']!=key:
                    raise StagingError('POLICY_REVISION_CONFLICT','Changed policy requires a new revision.',409)
            c.execute("INSERT OR IGNORE INTO documents VALUES('policy',?,?)",(key,canonical(body)))
        return dict(body,policy_id=key)
    def get(self,key):
        body=self.repo.get('policy',key);p=self.repo.get('package',body['package_id'])
        if body['references']!=p['references'] or body['reference_bundle_id']!=p['reference_bundle_id']:
            raise StagingError('POLICY_REFERENCE_CHANGED','Policy references differ from immutable package.',409)
        for value in body['references'].values():self.repo.artifact(value)
        return dict(body,policy_id=key)
