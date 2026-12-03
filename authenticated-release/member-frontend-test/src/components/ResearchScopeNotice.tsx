import { useAnalysisContext } from '../services/state';
import { finalRecommendationReadiness } from '../utils/recommendation';

export function ResearchScopeNotice() {
  const { researchAdvisory, comparison, forecast, ownerAcceptance } = useAnalysisContext();
  const research = researchAdvisory.data;
  const operating = comparison ? finalRecommendationReadiness(comparison) : null;
  if (!research) return researchAdvisory.error ? <p className="warning" role="status">
    Research evaluation unavailable: {researchAdvisory.error} <button onClick={researchAdvisory.retry}>Retry research evidence</button>
  </p> : null;
  return <details className="card research-scope-notice" style={{overflowWrap:'anywhere'}}>
    <summary>Research readiness: {research.final_recommendation.status} · Owner approval: {ownerAcceptance?.data?.company_implementation_approval ?? 'Unavailable'} · Scope and operating limitations</summary>
    <p>Weighted evaluation: <strong>{research.evaluation_status}</strong>. Research recommendation: <strong>{research.final_recommendation.status}</strong> · {research.final_recommendation.distribution_model}.
      {' '}Current owner implementation approval: <strong>{ownerAcceptance?.data?.company_implementation_approval ?? 'Unavailable'}</strong>.</p>
    <p>Original archived approval: {research.official_approval_status} (unchanged). Public deployment approval: {ownerAcceptance?.data?.public_deployment_approval ?? 'Unavailable'}. {ownerAcceptance?.data?.scope}</p>
    <p>The archived {research.scope} paired comparison covers {research.products} products. Its forecast input is identified by SHA-256 <code>{research.forecast_sha256}</code>.
      {' '}The current Sales Forecast{forecast.data ? ` (${forecast.data.products} products in the selected view)` : ''}{forecast.data?.provenance?.sha256 === research.forecast_sha256 ? ' matches that forecast artifact. The physical simulation cohort is narrower than the full forecast.' : ' has not been reconciled to this research workload.'} No simulation was rerun.</p>
    <p>Strict operating recommendation: {operating?.scenario ? 'Available for review' : 'NOT_READY'}. Owner approval does not satisfy missing operational evidence.</p>
    {operating?.blockers?.length ? <ul>{operating.blockers.map(reason => <li key={reason}>{reason}</li>)}</ul> : null}
    {comparison?.recommendation?.rationale && <p>{comparison.recommendation.rationale}</p>}
  </details>;
}
