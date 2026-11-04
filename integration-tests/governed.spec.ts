import {test,expect} from '@playwright/test';
const P='/api/staging/v1/governed';
test.beforeEach(async({page})=>{await page.addInitScript(()=>sessionStorage.setItem('medtek-preview-session','active'));});
test('read-only company profiles preserve network parity and deny execution',async({page,request})=>{
 await page.goto('/simulation');await expect(page.getByText('Governed experiment profiles',{exact:true})).toBeVisible();await page.getByRole('button',{name:'Inspect proposed network profiles'}).click();const panel=page.getByTestId('governed-profiles');await expect(panel).toContainText('549 products');await expect(panel).toContainText('CENTRALIZED');await expect(panel).toContainText('DECENTRALIZED');await expect(panel).toContainText('DENIED');await expect(panel.getByText(/RESOURCE_UTILIZATION: Unavailable/)).toHaveCount(2);
 await page.getByLabel('Proposed experiment scope').selectOption('COSTED476');await expect(panel).toHaveCount(0);await page.getByRole('button',{name:'Inspect proposed network profiles'}).click();await expect(page.getByTestId('governed-profiles')).toContainText('476 products');
 const denied=await request.post(P+'/runs',{data:{execution_class:'CAPSTONE_EXPERIMENT',scope:'COSTED476',approved:true}});expect(denied.status()).toBe(403);
});
test('governed miniature HTTP results cannot become company DSS results',async({request})=>{
 const r=await request.post(P+'/runs',{data:{execution_class:'ENGINEERING_DEMO',acknowledge_fixture:true,scope:'COSTED476',seed:42}});expect(r.status()).toBe(200);const b=await r.json();expect(b.company_workload_executed).toBe(false);expect(b.forecast_package_id).toBeNull();expect(b.networks).toHaveLength(2);expect(b.networks.every((n:any)=>n.kpis.length===7)).toBe(true);expect((await request.get(P+'/runs/'+b.run_id)).status()).toBe(200);
 expect((await request.get('/api/staging/v1/simulation-runs/'+b.run_id)).status()).toBe(404);
});
