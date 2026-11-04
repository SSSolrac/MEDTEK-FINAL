import {test,expect} from '@playwright/test';
test('release handoff proposes an immutable plan while approvals and execution remain absent',async({request})=>{
 const prefix='/api/staging/v1/governed';const r=await request.post(prefix+'/handoff/plans',{data:{scope:'COSTED476',seed:42,variant:'REFERENCE'}});expect(r.status()).toBe(200);const p=await r.json();expect(p.accounting.source_products).toBe(758);expect(p.accounting.source_records).toBe(39416);expect(Object.keys(p.required_decisions)).toHaveLength(8);expect(p.company_execution).toBe('DENIED');expect(p.execution_enabled).toBe(false);
 const second=await(await request.get(prefix+'/handoff/plans/'+p.plan_id)).json();expect(second.plan_id).toBe(p.plan_id);expect((await request.post(prefix+'/handoff/validate',{data:{approved:true}})).status()).toBe(422);
 expect((await request.post(prefix+'/runs',{data:{execution_class:'CAPSTONE_EXPERIMENT',approved:true}})).status()).toBe(403);
});
