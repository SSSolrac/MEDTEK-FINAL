from tests.staging_support import BaseCase
class GovernanceAPITests(BaseCase):
    def test_policy_candidate_approval_rule_readiness_and_boundary_endpoints(self):
        base='/api/staging/v1';candidates=[]
        with self.client() as client:
            for key in [self.a,self.b]:
                r=client.post(f'{base}/forecast-scenarios/{key}/policies',json={});self.assertEqual(r.status_code,201,r.text);pid=r.json()['policy_id']
                self.assertEqual(client.get(base+'/policies/'+pid).status_code,200)
                self.assertEqual(len(client.get(f'{base}/forecast-scenarios/{key}/policies').json()),1)
                r=client.post(f'{base}/forecast-scenarios/{key}/candidates',json={'policy_id':pid});self.assertEqual(r.status_code,201,r.text);cid=r.json()['candidate_id'];candidates.append(cid)
                self.assertEqual(client.get(base+'/candidates/'+cid).status_code,200)
                scope=client.get(base+'/candidates/'+cid+'/scope?limit=1').json();self.assertEqual(len(scope['records']),1);self.assertGreater(scope['count'],1)
                r=client.post(base+'/approval-requests',json={'candidate_id':cid});self.assertEqual(r.status_code,201,r.text)
                self.assertEqual(client.get(base+'/approval-requests/'+r.json()['request_id']).json()['approval_process_status'],'PENDING')
                r=client.post(base+'/rule-requests',json={'candidate_id':cid});self.assertEqual(r.status_code,201,r.text)
                self.assertEqual(client.get(base+'/rule-requests/'+r.json()['request_id']).json()['normalization_status'],'NOT_CONFIGURED')
                cap=client.get(f'{base}/forecast-scenarios/{key}/capabilities');self.assertEqual(cap.status_code,200,cap.text);self.assertIsNone(cap.json()['cost_reference']['strict_tlc'])
            self.assertEqual(client.get(base+'/decision-rules').json()['status'],'NOT_CONFIGURED')
            r=client.post(base+'/workflow-readiness',json={'left_candidate_id':candidates[0],'right_candidate_id':candidates[1]});self.assertEqual(r.status_code,200,r.text)
            cases=r.json()['cases'];self.assertEqual(len(cases),4);self.assertTrue(all(c['result_id'] is None and c['numerical_readiness']=='BLOCKED' for c in cases))
            boundary=client.get(base+'/boundary-status').json();self.assertFalse(boundary['official_activation_supported']);self.assertEqual(boundary['official_selection_status'],'PENDING')
            for path in ['/official-selection','/enable-execution','/approval-requests/'+('0'*64)+'/approve']:
                self.assertEqual(client.post(base+path,json={}).status_code,404)
    def test_quantitative_override_rejected_and_no_canonical_alias_guess(self):
        with self.client() as c:
            r=c.post(f'/api/staging/v1/forecast-scenarios/{self.a}/policies',json={'initial_stock':0})
            self.assertEqual(r.status_code,422)
            r=c.post(f'/api/staging/v1/forecast-scenarios/{self.a}/policies',json={'mode':'REFRESH'})
            self.assertEqual(r.status_code,422)
            self.assertEqual(c.get('/api/staging/v1/policies/'+'0'*64).status_code,404)
