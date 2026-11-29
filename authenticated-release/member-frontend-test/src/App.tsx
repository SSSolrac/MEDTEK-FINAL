import {lazy,Suspense,useEffect,useState} from 'react';
import {Link,useLocation,useNavigate} from 'react-router-dom';
import LegacyApp from './LegacyApp';
import {capturePasswordRecoveryToken,clearPasswordRecoveryToken} from './services/auth';
// Keep the current app and its styles as default; load governed UI only explicitly.
const IntegratedApp=lazy(()=>import('./integration/App'));

/**
 * Supabase email actions return to the project Site URL. Consume only the
 * callback status, never the token/code, and replace the URL before rendering
 * a user-facing message. The MedTek session is still established by /auth/login.
 */
function AuthRedirectNotice(){
 const location=useLocation();
 const navigate=useNavigate();
 const [message,setMessage]=useState('');
 useEffect(()=>{
  const query=new URLSearchParams(location.search);
  const fragment=new URLSearchParams(location.hash.replace(/^#/,'').replace(/^\?/,'&'));
  const errorCode=query.get('error_code')||fragment.get('error_code');
  const error=query.has('error')||fragment.has('error');
  const authReturn=query.has('code')||fragment.has('access_token')||fragment.has('token_hash')||fragment.has('type');
  const recoveryCallback=fragment.get('type')==='recovery'&&Boolean(fragment.get('access_token'));
  if(location.pathname!=='/reset-password'&&!recoveryCallback)clearPasswordRecoveryToken();
  if(!errorCode&&!error&&!authReturn)return;
  const accessToken=fragment.get('access_token');
  if(!errorCode&&!error&&fragment.get('type')==='recovery'&&accessToken){
   capturePasswordRecoveryToken(accessToken);
   navigate('/reset-password',{replace:true,state:location.state});
   return;
  }
  if(errorCode==='otp_expired'){
   setMessage('This email link has expired or was already used. If you have confirmed your account, sign in; otherwise ask a project owner for a fresh invitation.');
  }else if(error){
   setMessage('The email link could not be completed. If your account is confirmed, try signing in; otherwise ask a project owner for a fresh invitation.');
  }else if(fragment.get('type')==='recovery'){
   setMessage('The recovery link is incomplete or expired. Request a new password reset email.');
  }else{
   setMessage('The email link returned to MedTek. Sign in with your invited account to continue.');
  }
  // Do not leave access tokens, one-time codes, or raw provider errors in the
  // address bar/history. They are not used by this backend-session flow.
  navigate(location.pathname,{replace:true,state:location.state});
 },[location.hash,location.pathname,location.search,location.state,navigate]);
 if(!message)return null;
 return <aside className="auth-redirect-notice" role="status">
  <span>{message}</span>
  <Link to="/login">Go to sign in</Link>
  <button type="button" aria-label="Dismiss email link message" onClick={()=>setMessage('')}>Dismiss</button>
 </aside>;
}

export default function App(){
 return <>
  <AuthRedirectNotice />
  {import.meta.env.VITE_BACKEND_MODE==='governed'
   ? <Suspense fallback={<p role="status">Loading governed review…</p>}><IntegratedApp /></Suspense>
   : <LegacyApp />}
 </>;
}
