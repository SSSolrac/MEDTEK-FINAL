# Frontend weighted evaluation integration

Branch verified: `frontend-weighted-evaluation`. Working tree was clean before edits.
No commit, push, staging, backend edit, production import, or data regeneration was performed.
The approved layout, styles, charts and raw evidence components remain intact.
A scoped wrapping style on the new metadata description prevents long backend identifiers
from expanding the mobile page; the baseline stylesheet is unchanged.

## Audit before editing

- Recommendation types and snake-case response were in `src/types/index.ts` and `src/services/api.ts`.
- Latest simulation requests already used Promise.allSettled for KPI/cost/recommendation.
- Decision Support displayed manuscript references but permanently unavailable scores/contributions.
- `finalRecommendationReadiness` unconditionally blocked weighted readiness because it assumed no scoring API existed.
- Overview and CSV already consumed that shared helper; they could retain the same architecture.
- `backendRecommendationState` could label a diagnostic selection as “Recommended”; it now explicitly labels it diagnostic.
- The new `/evaluation` contract is additive. Its status/metadata/scenario items/null numerical values are now typed and adapted.
- Existing backend recommendation keys, KPI/cost identifiers and raw evidence remain unchanged.

The audit was reported before editing. The minimum integration scope was the adapter/types,
shared gate, Decision Support evidence, Overview display, export and evidence notices.

## Exact changed/new files

- `src/types/index.ts`
- `src/services/api.ts`
- `src/utils/recommendation.ts`
- `src/utils/report.ts`
- `src/pages/DecisionSupport.tsx`
- `src/pages/Overview.tsx`
- `src/components/ui.tsx`
- `src/components/DecisionEvidence.tsx`
- `src/components/WeightedEvaluationDetails.tsx`
- `tests/decision-support.test.mjs`
- `tests/fixtures/weighted-evaluation.mjs`
- `tests/weighted-evaluation.test.mjs`
- `tests/weighted-evaluation.spec.ts`
- `FRONTEND_WEIGHTED_EVALUATION_INTEGRATION.md`

Timestamped backups of existing edited files and retained verification logs:
`/private/tmp/medtek_frontend_weighted_20261008_000520`. Backups are outside the repository and were not committed/staged.

## Endpoint and type contract

Consumes `GET /api/simulation/runs/{simulation_run_id}/evaluation` using the same
latest stored run ID as KPI/cost/recommendation requests. An evaluation response
from a different run is refused, without changing backend identifiers.

Added typed EvaluationResponse, criterion/KPI wire DTOs and camel-case
WeightedEvaluation/WeightedScenarioEvaluation/WeightedKPIEvaluation models.
They retain run/evaluation IDs, rule version/hash/provenance, raw status strings,
missing-KPI policy, scenario readiness, nullable scores/difference, every KPI's
weight/direction/raw value/status/unit, normalization status/method/parameters/
provenance, benchmark result/provenance, blockers, notes, evidence origin and time.
Optional explicit recommendation fields are supported without being inferred.

Numbers are accepted only when supplied as finite backend numbers. Null, absent,
stringified or nonfinite analytical values remain null. A legitimately supplied
numeric zero stays zero. No frontend normalization, contribution multiplication,
score aggregation, scenario min-max or missing-weight redistribution was added.

## Partial-result behavior

The latest workflow uses four Promise.allSettled requests. Missing/404/failed
weighted evaluation becomes null evaluation plus explicit loadErrors.evaluation;
successful run metadata, KPIs, costs and diagnostic recommendation survive.
The existing partial-evidence notice labels weighted evaluation correctly.
No evaluation failure becomes a total page error or a frontend scoring fallback.
Partial scenario items remain visible; the missing scenario is not manufactured.

## Shared authoritative readiness

Decision Support, Overview and CSV use the same finalRecommendationReadiness helper:
weighted evaluation must be exactly READY, and the backend must explicitly supply
a READY recommended scenario (recommendation endpoint, or optional evaluation
recommendation fields). Conflicting backend rule versions/readiness withhold it.
Cost/service winners, recommendation text, old status alone, KPI presence or cost
comparison cannot create a final scenario. Diagnostic comparison readiness does
not override the weighted gate.

The old supporting helper now says “Diagnostic selection”, never an unweighted
“Recommended”. Diagnostic cost/service winners remain separately visible. Existing
backend raw statuses are retained, and long blocker codes are presented through
the existing evidence-text helper without changing their analytical meaning.

## Decision Support, Overview and export

Decision Support keeps its existing cards and renders backend weighted evaluation
metadata and a scrollable KPI table in the existing contributions card. Weights
come from returned backend rule metadata when available. Existing manuscript
references remain visibly labeled references if no evaluation metadata is available.
The frontend never silently applies those reference weights.

The table exposes raw values/status, directions, normalization status, supplied
normalized scores/contributions and benchmark status. Methods/parameters/provenance
and blockers are inspectable. Strict TLC remains its own row; scenario-comparable
cost cannot replace it. Missing RU remains unavailable while its backend 5% weight
remains visible. Overall/difference values use backend numbers only.

Overview displays a final configuration only through the same authoritative gate.
CSV preserves existing raw evidence/diagnostics and adds weighted metadata/KPI rows,
including parameters/provenance/status/null fields. The final recommendation row
uses the shared gate; no diagnostic winner is promoted. Missing CSV numeric values
remain “Not supplied”, not zero. UI missing scores use “Not available”.

## Verification results

- `npm ci`: locked dependencies installed; no dependency manifest/lock changes.
- `npm run typecheck`: passed.
- `node --test tests/*.test.mjs`: **70 passed**, zero failed/skipped (59 existing + 11 new).
- Full UI suite `npm test -- --workers=1`: **28 passed** (25 existing + 3 new).
- Final focused UI suite: **3 passed**, including actual READY CSV download after its added assertions.
- `npm run build`: passed; production artifacts generated only in ignored `dist/`.
- `git diff --check`: passed.
- Backend tracked-file/data hash checks: **136 unchanged**, including production DB.
- No staged files exist; no backend/data files are staged or modified.
- No hardcoded local `/Users/` paths, analytical scores or selected winners were introduced into production frontend source.
- READY analytical numbers/winners exist only in synthetic test fixtures supplied as backend responses.

The initial four-worker browser run had two existing test timeouts under resource
contention and a new mobile-wrap failure. The mobile issue was fixed within the
new component; serial full-suite verification passed without weakening existing
browser assertions. A new RU assertion initially matched the “0%” suffix in other
criteria's 30% weight; it was corrected to inspect the RU row specifically.

Tests cover current NOT_READY evidence, READY backend values, failed weighted
endpoint preservation, missing RU/TLC/no substitution, null/nonfinite handling,
explicit recommendation gating, cross-page/CSV consistency, partial scenarios,
version conflicts and unchanged viewport behavior at 1440/768/390 px.

## Backend/production safety and expected state

Production SHA256 before = after:
`097af35528e7af6b496c404c357f588f92a042a4f14f5b40ce2793954b8b19e1`

Production counts remain **1 forecast run and 1 simulation run**. No new weighted
evaluation was persisted into production for testing. No backend analytical logic,
scoring rules, manuscript weights, simulation outputs or client/model-ready data
were changed.

Expected current production UI:

- Weighted Evaluation: NOT_READY / Insufficient Evidence
- Centralized overall score: Not available
- Decentralized overall score: Not available
- Score difference: Not available
- Final recommended scenario: unavailable
- Supporting diagnostic cost/service winners: Decentralized when those fields are supplied by the backend

Remaining backend blockers are strict TLC readiness, defensible RU capacity
evidence, and configured/approved common fixed normalization rules. None is
replaced with zero, guessed bounds or scenario-comparable cost.

Saved historical backend records are displayed as supplied; the frontend does
not manufacture diagnostic winners if those records do not contain them.
