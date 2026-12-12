import { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Activity, ArrowLeft, ArrowRight, HeartPulse, ShieldCheck } from 'lucide-react';
import { ErrorNotice } from '../components/Primitives';
import { api } from '../lib/api';
import { useAuth } from '../state/AuthContext';

const weekDays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const specialties = ['General Practice', 'Dental', 'Pediatrics', 'Dermatology', 'Gynecology', 'Cardiology', 'Orthopedics', 'Physiotherapy', 'Other'];

function createOrganizationCode(name: string) {
  return name.normalize('NFKD').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 28).toUpperCase();
}

export function RegisterPage() {
  const { user, loading, register } = useAuth();
  const navigate = useNavigate();
  const [registrationOpen, setRegistrationOpen] = useState(false);
  const [checking, setChecking] = useState(true);
  const [checkError, setCheckError] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [organizationType, setOrganizationType] = useState<'hospital' | 'clinic'>('hospital');
  const [organizationName, setOrganizationName] = useState('');
  const [organizationCode, setOrganizationCode] = useState('');
  const [codeEdited, setCodeEdited] = useState(false);
  const [clinicType, setClinicType] = useState('General Practice');
  const [logoUrl, setLogoUrl] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [doctorName, setDoctorName] = useState('');
  const [registrationNumber, setRegistrationNumber] = useState('');
  const [specialization, setSpecialization] = useState('General Practice');
  const [clinicMobile, setClinicMobile] = useState('');
  const [clinicContact, setClinicContact] = useState('');
  const [address, setAddress] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('Maharashtra');
  const [postalCode, setPostalCode] = useState('');
  const [consultationTimings, setConsultationTimings] = useState('');
  const [workingDays, setWorkingDays] = useState<string[]>([]);
  const [servicesText, setServicesText] = useState('Consultation');
  const [enablePharmacy, setEnablePharmacy] = useState(false);
  const [enableLaboratory, setEnableLaboratory] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [hospitalPhone, setHospitalPhone] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [termsAccepted, setTermsAccepted] = useState(false);

  useEffect(() => {
    let active = true;
    api.get<{ registration_open: boolean }>('/auth/registration-status')
      .then((response) => { if (active) setRegistrationOpen(response.data.registration_open); })
      .catch(() => { if (active) setCheckError('SmartCare setup could not be checked. Confirm the API is running and migrations are current, then refresh.'); })
      .finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, []);

  if (!loading && user) return <Navigate to="/" replace />;

  function updateOrganizationName(value: string) {
    setOrganizationName(value);
    if (!codeEdited) setOrganizationCode(createOrganizationCode(value));
  }

  function toggleDay(day: string) {
    setWorkingDays((current) => current.includes(day) ? current.filter((value) => value !== day) : [...current, day]);
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    if (password !== confirmPassword) { setError('The passwords do not match.'); return; }
    if (organizationType === 'clinic' && workingDays.length === 0) { setError('Choose at least one clinic working day.'); return; }
    setBusy(true);
    try {
      await register({
        organization_type: organizationType,
        organization_name: organizationName.trim(),
        organization_code: organizationCode.trim().toUpperCase(),
        clinic_type: organizationType === 'clinic' ? clinicType : '',
        logo_url: organizationType === 'clinic' ? logoUrl.trim() : '',
        owner_name: organizationType === 'clinic' ? ownerName.trim() : '',
        doctor_name: organizationType === 'clinic' ? doctorName.trim() : '',
        medical_registration_number: organizationType === 'clinic' ? registrationNumber.trim() : '',
        specialization: organizationType === 'clinic' ? specialization : '',
        clinic_mobile: organizationType === 'clinic' ? clinicMobile : '',
        contact_number: organizationType === 'clinic' ? clinicContact.trim() : '',
        address: organizationType === 'clinic' ? address.trim() : '',
        city: city.trim(),
        state: stateName.trim(),
        postal_code: organizationType === 'clinic' ? postalCode.trim() : '',
        consultation_timings: organizationType === 'clinic' ? consultationTimings.trim() : '',
        working_days: organizationType === 'clinic' ? workingDays : [],
        available_services: organizationType === 'clinic' ? servicesText.split(',').map((service) => service.trim()).filter(Boolean) : [],
        enable_pharmacy: organizationType === 'clinic' && enablePharmacy,
        enable_laboratory: organizationType === 'clinic' && enableLaboratory,
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        phone: organizationType === 'clinic' ? clinicMobile : hospitalPhone.trim(),
        password,
        terms_accepted: termsAccepted,
      });
      navigate('/', { replace: true, state: { registrationComplete: true } });
    } catch (requestError) {
      if (axios.isAxiosError<{ detail?: string | { message?: string } }>(requestError)) {
        const detail = requestError.response?.data?.detail;
        setError(typeof detail === 'string' ? detail : detail?.message || 'Registration could not reach the API. Check the connection and try again.');
      } else setError('Registration could not be completed. Check the form and try again.');
    } finally { setBusy(false); }
  }

  return <div className="login-layout"><section className="login-panel"><Link className="brand-row login-brand" to="/login"><span className="brand-mark"><HeartPulse size={22} /></span><span><strong>SmartCare</strong><small>CARE WORKSPACE</small></span></Link><div className="login-copy"><span className="soft-label"><Activity size={14} /> ORGANIZATION ONBOARDING</span><h1>Your practice,<br /><em>connected.</em></h1><p>Register an independent clinic or hospital. Each organization gets its own isolated workspace.</p></div><div className="login-trust"><ShieldCheck size={17} /><span>Separate organization data</span><span className="trust-line" /><span>Argon2 password storage</span></div></section><section className="login-form-side register-form-side"><div className="login-form-wrap registration-form-wrap"><Link className="register-back" to="/login"><ArrowLeft size={14} /> Back to sign in</Link><div className="eyebrow">CREATE A WORKSPACE</div><h2>Register SmartCare</h2><p className="muted-copy">Choose your organization type and create its administrator account.</p>
    {checking && <p className="registration-status" role="status">Checking registration availability…</p>}
    {!checking && checkError && <ErrorNotice message={checkError} />}
    {!checking && !checkError && !registrationOpen && <><ErrorNotice message="Self-registration is disabled in production until an email or SMS verification provider is configured. Contact your system administrator." /><div className="login-footnote">For a local installation, use the documented administrator setup command from the backend folder.</div></>}
    {!checking && !checkError && registrationOpen && <>
      <div className="registration-warning">Development mode: email/SMS verification is not configured. New accounts are marked unverified and are permitted only in this development environment.</div>
      {error && <ErrorNotice message={error} />}
      <form onSubmit={submit} className="form-stack registration-fields">
        <fieldset className="organization-type-choice registration-span"><legend>Organization type</legend><label className={organizationType === 'hospital' ? 'organization-option selected' : 'organization-option'}><input type="radio" name="organization-type" checked={organizationType === 'hospital'} onChange={() => setOrganizationType('hospital')} /><span><strong>Register a hospital</strong><small>Hospital departments and inpatient workflows</small></span></label><label className={organizationType === 'clinic' ? 'organization-option selected' : 'organization-option'}><input type="radio" name="organization-type" checked={organizationType === 'clinic'} onChange={() => setOrganizationType('clinic')} /><span><strong>Register a clinic</strong><small>Independent clinic or doctor-owned practice</small></span></label></fieldset>
        <label>{organizationType === 'clinic' ? 'Clinic name' : 'Hospital name'}<input required minLength={2} maxLength={160} autoComplete="organization" value={organizationName} onChange={(event) => updateOrganizationName(event.target.value)} placeholder={organizationType === 'clinic' ? 'e.g. Green Valley Clinic' : 'e.g. Green Valley Hospital'} /></label>
        <label>{organizationType === 'clinic' ? 'Clinic ID / workspace code' : 'Hospital ID / workspace code'}<input required minLength={2} maxLength={32} pattern="[A-Za-z0-9][A-Za-z0-9_-]*" autoCapitalize="characters" value={organizationCode} onChange={(event) => { setOrganizationCode(event.target.value); setCodeEdited(true); }} placeholder="e.g. GREEN-VALLEY" /><small>Unique code used to identify this workspace at sign in.</small></label>
        {organizationType === 'clinic' && <>
          <label>Clinic type<select value={clinicType} onChange={(event) => setClinicType(event.target.value)}><option>General Practice</option><option>Specialty Clinic</option><option>Dental Clinic</option><option>Diagnostic Clinic</option><option>Other</option></select></label>
          <label>Clinic logo URL (optional)<input type="url" maxLength={500} value={logoUrl} onChange={(event) => setLogoUrl(event.target.value)} placeholder="https://example.com/logo.png" /></label>
          <label>Owner / administrator name<input required minLength={2} maxLength={160} value={ownerName} onChange={(event) => setOwnerName(event.target.value)} placeholder="Clinic owner" /></label>
          <label>Doctor name<input required minLength={2} maxLength={160} value={doctorName} onChange={(event) => setDoctorName(event.target.value)} placeholder="Lead doctor" /></label>
          <label>Medical registration number<input required maxLength={80} value={registrationNumber} onChange={(event) => setRegistrationNumber(event.target.value)} placeholder="Medical council registration" /></label>
          <label>Specialization<select value={specialization} onChange={(event) => setSpecialization(event.target.value)}>{specialties.map((value) => <option key={value}>{value}</option>)}</select></label>
          <label>Clinic mobile<input required type="tel" inputMode="numeric" maxLength={16} value={clinicMobile} onChange={(event) => setClinicMobile(event.target.value)} placeholder="10-digit Indian mobile" /></label>
          <label>Clinic contact number<input required type="tel" maxLength={30} value={clinicContact} onChange={(event) => setClinicContact(event.target.value)} placeholder="Clinic phone / landline" /></label>
          <label className="registration-span">Complete address<input required maxLength={1000} autoComplete="street-address" value={address} onChange={(event) => setAddress(event.target.value)} placeholder="Building, street, area" /></label>
          <label>City<input required maxLength={100} autoComplete="address-level2" value={city} onChange={(event) => setCity(event.target.value)} placeholder="City" /></label>
          <label>State<input required maxLength={100} autoComplete="address-level1" value={stateName} onChange={(event) => setStateName(event.target.value)} /></label>
          <label>PIN code<input required inputMode="numeric" pattern="[1-9][0-9]{5}" minLength={6} maxLength={6} autoComplete="postal-code" value={postalCode} onChange={(event) => setPostalCode(event.target.value)} placeholder="6-digit PIN" /></label>
          <label>Consultation timings<input required maxLength={200} value={consultationTimings} onChange={(event) => setConsultationTimings(event.target.value)} placeholder="e.g. 09:00–13:00, 17:00–20:00" /></label>
          <div className="registration-span working-day-field"><span>Working days</span><div className="working-day-options">{weekDays.map((day) => <label key={day}><input type="checkbox" checked={workingDays.includes(day)} onChange={() => toggleDay(day)} />{day.slice(0, 3)}</label>)}</div></div>
          <label className="registration-span">Available services<input required maxLength={500} value={servicesText} onChange={(event) => setServicesText(event.target.value)} placeholder="Consultation, vaccination, follow-up" /><small>Separate services with commas.</small></label>
          <fieldset className="registration-feature-options registration-span"><legend>Optional clinic modules</legend><label><input type="checkbox" checked={enablePharmacy} onChange={(event) => setEnablePharmacy(event.target.checked)} /> Pharmacy and medicine inventory</label><label><input type="checkbox" checked={enableLaboratory} onChange={(event) => setEnableLaboratory(event.target.checked)} /> Laboratory orders and reports</label></fieldset>
        </>}
        <label>Administrator full name<input required minLength={2} maxLength={160} autoComplete="name" value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Your full name" /></label>
        <label>Administrator email<input required type="email" maxLength={254} autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@clinic.com" /><small>Also used as the organization contact email.</small></label>
        {organizationType === 'hospital' && <label>Administrator mobile<input type="tel" maxLength={30} autoComplete="tel" value={hospitalPhone} onChange={(event) => setHospitalPhone(event.target.value)} placeholder="Optional mobile number" /></label>}
        <label>Password<input required type="password" minLength={12} maxLength={128} autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 12 characters" /></label>
        <label>Confirm password<input required type="password" minLength={12} maxLength={128} autoComplete="new-password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} placeholder="Enter the password again" /></label>
        <label className="terms-consent registration-span"><input type="checkbox" required checked={termsAccepted} onChange={(event) => setTermsAccepted(event.target.checked)} /><span>I confirm I am authorized to register this organization and have read the <a href="/development-terms.txt" target="_blank" rel="noreferrer">development terms</a> and <a href="/development-privacy.txt" target="_blank" rel="noreferrer">privacy notice</a>.</span></label>
        <button className="button button-primary button-full registration-submit" disabled={busy}>{busy ? 'Creating workspace…' : 'Create organization and administrator'}<ArrowRight size={17} /></button>
      </form>
    </>}
    <div className="login-footnote"><Link to="/login">Already have an account? Sign in</Link></div>
  </div></section></div>;
}
