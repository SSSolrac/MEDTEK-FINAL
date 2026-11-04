import {lazy,Suspense} from 'react';
import LegacyApp from './LegacyApp';
// Keep the current app and its styles as default; load governed UI only explicitly.
const IntegratedApp=lazy(()=>import('./integration/App'));
export default function App(){
 return import.meta.env.VITE_BACKEND_MODE==='governed'
  ? <Suspense fallback={<p role="status">Loading governed review…</p>}><IntegratedApp /></Suspense>
  : <LegacyApp />;
}
