import { Card, PageHeader, State } from '../components/ui';
import { ResearchScopeNotice } from '../components/ResearchScopeNotice';
import { useAnalysisContext, useResource } from '../services/state';
import { assumptionsService } from '../services/api';

export default function DataAssumptions() {
  const { comparison, portfolioForecast: forecast, researchAdvisory } = useAnalysisContext();
  const runId = comparison?.storedRun?.simulationRunId;
  const evidence = useResource(() => runId == null ? Promise.resolve(null) : assumptionsService.get(runId), [runId]);
  return <div style={{overflowWrap:'anywhere'}}><PageHeader title="Data & Assumptions" eyebrow="" />
    <ResearchScopeNotice />
    <Card title="Sales Forecast provenance">
      {forecast.data ? <><p>Source identity: <code>{forecast.data.id}</code>. {forecast.data.products} products; {forecast.data.horizon} weeks. Quantities combine product-level base units, not revenue.</p>
      <p>Saved model assignments and validation metrics come from the checksum-verified forecast and its original selection artifact. They are product-level backtests, not observed 2026 accuracy. Missing metrics remain unavailable.</p>
      {forecast.data.provenance && <p>Research selection: {forecast.data.provenance.researchSelection}. Company approval: {forecast.data.provenance.companyImplementationApproval}. Forecast SHA-256: <code>{forecast.data.provenance.sha256}</code>.</p>}</> : <State loading={forecast.loading} error={forecast.error} retry={forecast.retry} />}
    </Card>
    <Card title="Archived research assumptions">
      {researchAdvisory.data ? <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(researchAdvisory.data.result.Decision_Evidence.Applied_Assumptions,null,2)}</pre> : <State loading={researchAdvisory.loading} error={researchAdvisory.error} retry={researchAdvisory.retry} />}
    </Card>
    <Card title="Stored run references — separate from archived research">
      {evidence.data ? <div className="table-wrap"><table><thead><tr><th>Reference</th><th>Value</th><th>Unit</th><th>Scope</th></tr></thead><tbody>{evidence.data.assumptions.map((item,index)=><tr key={index}><td>{item.id}</td><td>{item.value == null ? 'Not available' : typeof item.value === 'object' ? JSON.stringify(item.value) : String(item.value)}</td><td>{item.unit ?? 'Not supplied'}</td><td>{item.group}</td></tr>)}</tbody></table></div> : <State loading={evidence.loading} error={evidence.error} retry={evidence.retry} empty="Stored run references unavailable" />}
    </Card>
  </div>;
}
