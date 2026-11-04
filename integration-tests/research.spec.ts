import {test,expect} from '@playwright/test';
test.beforeEach(async({page})=>{await page.addInitScript(()=>sessionStorage.setItem('medtek-preview-session','active'));});
test('research scope, provenance, draft proposal and export preserve company denial',async({page})=>{
 await page.goto('/simulation');await page.getByRole('button',{name:'Inspect research evidence',exact:true}).click();
 await expect(page.getByTestId('research-coverage')).toContainText('758 products',{timeout:120000});
 await expect(page.getByTestId('forecast-evidence-status')).toContainText('NOT_VERIFIED_INVALID_EVALUATION');
 await page.getByLabel('Research opening exposure').selectOption('30');await page.getByRole('button',{name:'Save draft assumption proposal'}).click();await expect(page.getByText('Draft saved:',{exact:false})).toBeVisible();
 const download=page.waitForEvent('download');await page.getByRole('button',{name:'Export research evidence and forecast limitations'}).click();expect((await download).suggestedFilename()).toBe('medtek-research-evidence.json');await expect(page.getByRole('alert')).toHaveCount(0);
});
test('miniature sensitivity is labelled Engineering Demonstration and has no final selection',async({page})=>{
 await page.goto('/decision');await page.getByLabel('Research sensitivity parameter').selectOption('customer_lead_multiplier');await page.getByRole('button',{name:'Run engineering sensitivity demonstration'}).click();await expect(page.getByTestId('research-sensitivity')).toContainText('ENGINEERING_DEMONSTRATION_NOT_COMPANY');await expect(page.getByTestId('research-sensitivity').locator('summary')).toHaveCount(3);
});
test('B cannot inherit A representativeness or execution rights',async({page,request})=>{
 await page.goto('/simulation');await page.getByLabel('Forecast scenario').selectOption('e3e08f9ff4af1b65505cf99d41e681f7a07f4a8a33dc8acdcdea4077f0ae8e35');await expect(page.getByText('Scenario B forecast is preserved.',{exact:false})).toBeVisible();
 expect((await request.post('/api/staging/v1/research/sensitivity/demo',{data:{execution_class:'CAPSTONE_EXPERIMENT',acknowledge_fixture:true,seed:101,scope:'COSTED476',cases:['REFERENCE']}})).status()).toBe(403);
});
