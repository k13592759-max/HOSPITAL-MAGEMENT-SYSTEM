import { useState } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import axios from 'axios';
import { Activity, ArrowRight, Eye, EyeOff, HeartPulse, ShieldCheck } from 'lucide-react';
import { useAuth } from '../state/AuthContext';
import { ErrorNotice } from '../components/Primitives';

export function LoginPage() {
  const { user, loading, signIn } = useAuth();
  const location = useLocation();
  const [identifier, setIdentifier] = useState('');
  const [organizationCode, setOrganizationCode] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  if (!loading && user) return <Navigate to={location.state?.from?.pathname || '/'} replace />;

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setBusy(true);
    try { await signIn(identifier, password, organizationCode); }
    catch (requestError) {
      if (axios.isAxiosError<{ detail?: string | { message?: string } }>(requestError)) {
        const detail = requestError.response?.data?.detail;
        setError(typeof detail === 'string' ? detail : detail?.message || 'Sign in failed. Check your email or mobile, password, and workspace code.');
      } else setError('Sign in failed. Check your email or mobile, password, and workspace code.');
    } finally { setBusy(false); }
  }

  return <div className="login-layout"><section className="login-panel"><Link className="brand-row login-brand" to="/"><span className="brand-mark"><HeartPulse size={22} /></span><span><strong>SmartCare</strong><small>CARE WORKSPACE</small></span></Link><div className="login-copy"><span className="soft-label"><Activity size={14} /> YOUR PRACTICE, IN SYNC</span><h1>Care workflows,<br /><em>connected.</em></h1><p>A separate, role-based workspace for every hospital and clinic.</p></div><div className="login-trust"><ShieldCheck size={17} /><span>Organization-scoped data</span><span className="trust-line" /><span>Role-based access</span></div></section><section className="login-form-side"><div className="login-form-wrap"><div className="eyebrow">WELCOME BACK</div><h2>Sign in to SmartCare</h2><p className="muted-copy">Use your registered email or Indian mobile number.</p>{error && <ErrorNotice message={error} />}<form onSubmit={submit} className="form-stack"><label>Email or mobile<input type="text" inputMode="email" autoComplete="username" required maxLength={254} value={identifier} onChange={(event) => setIdentifier(event.target.value)} placeholder="you@clinic.com or 9876543210" /></label><label className="password-input-label">Password<span className="password-input-wrap"><input type={showPassword ? 'text' : 'password'} autoComplete="current-password" required maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" /><button className="password-visibility" type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword((current) => !current)}>{showPassword ? <EyeOff size={16} /> : <Eye size={16} />}</button></span></label><label>Clinic / hospital code <small>(only needed if your login is used in multiple workspaces)</small><input type="text" autoCapitalize="characters" maxLength={32} value={organizationCode} onChange={(event) => setOrganizationCode(event.target.value)} placeholder="e.g. GREEN-VALLEY" /></label><button className="button button-primary button-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}<ArrowRight size={17} /></button></form><div className="login-footnote"><strong>New to SmartCare?</strong> <Link to="/register">Register a hospital or independent clinic.</Link><small>Password reset, email/SMS verification and organization switching are not configured in this development version. Use a workspace code if the same login belongs to multiple organizations.</small></div></div></section></div>;
}
