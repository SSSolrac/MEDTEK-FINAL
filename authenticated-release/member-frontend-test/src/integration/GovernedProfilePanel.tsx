import { useRef, useState } from 'react';
import { Card } from '../components/ui';
import { api } from './api';
type Profile = { scope: string; network: string; product_count: number; demand_rows: number; profile_id: string; execution_state: string; accounting: {proposed_quantity: number; complement_quantity: number; source_quantity: number}; kpis: {code: string; value: number|null; status: string}[]; assumptions: {Parameter_ID: string; Unit: string; Evidence_Class: string; Reference_Value: string; Approval_State: string}[] };
const A='a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982';
export default function GovernedProfilePanel({contextPackageId}:{contextPackageId:string}) {
 const [scope,setScope]=useState('FLOW549'); const [data,setData]=useState<Profile[]|null>(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const seq=useRef(0);
 async function inspect(){const id=++seq.current;setData(null);setError('');setBusy(true);try {const rows=await Promise.all(['CENTRALIZED','DECENTRALIZED'].map(n=>api<Profile>(`/governed/profiles/${n}/${scope}`)));if(id===seq.current)setData(rows);}catch(e){if(id===seq.current)setError(e instanceof Error?e.message:'Profile inspection failed');}finally{if(id===seq.current)setBusy(false);}}
 return <Card title="Governed experiment profiles" subtitle="Read-only research workload preparation. No company experiment is authorized.">
  <p>CAPSTONE_EXPERIMENT: DENIED. Official operation is disabled. Engineering demos remain separate.</p>
  {contextPackageId!==A ? <p>These profiles belong to the evaluated research workload. Other archived evidence requires separate approved workload preparation.</p> : <>
   <label>Proposed experiment scope <select aria-label="Proposed experiment scope" value={scope} onChange={e=>{seq.current++;setScope(e.target.value);setData(null);setError('');setBusy(false);}}><option value="FLOW549">Flow · 549 conditional candidates</option><option value="COSTED476">Cost and weight · 476 conditional candidates</option></select></label>
   <button type="button" onClick={inspect} disabled={busy}>{busy?'Inspecting saved profiles…':'Inspect proposed network profiles'}</button>
   {error&&<p role="alert">{error}</p>}
   {data&&<div data-testid="governed-profiles"><p>Same proposed demand in both alternatives; excluded and unresolved quantities retained. All KPI results are unavailable until an authorized run.</p>{data.map(p=><section key={p.network}><h3>{p.network} · {p.scope}</h3><p>{p.product_count} products · {p.accounting.proposed_quantity.toLocaleString(undefined,{maximumFractionDigits:6})} proposed units · {p.accounting.complement_quantity.toLocaleString(undefined,{maximumFractionDigits:6})} retained outside scope · {p.execution_state}</p><p>Profile: <code>{p.profile_id}</code></p><ul>{p.kpis.map(k=><li key={k.code}>{k.code}: Unavailable · {k.status}</li>)}</ul><details><summary>Parameter provenance and approvals</summary><ul>{p.assumptions.map(a=><li key={a.Parameter_ID}>{a.Parameter_ID}: {a.Reference_Value} {a.Unit} · {a.Evidence_Class} · {a.Approval_State}</li>)}</ul></details></section>)}</div>}
  </>}
 </Card>;
}
