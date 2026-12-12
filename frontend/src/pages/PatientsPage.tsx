import { useEffect, useMemo, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Search, UserPlus, X, AlertTriangle, ChevronRight, Filter, Download, Printer } from 'lucide-react';
import { api } from '../lib/api';
import type { Patient } from '../types';
import { EmptyState, ErrorNotice, FieldError, LoadingState, PageHeading } from '../components/Primitives';
import { useAuth } from '../state/AuthContext';
import { deletePatientDraft, listPatientDrafts, savePatientDraft, type PatientDraft } from '../lib/offlineDrafts';

const patientSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter at least 2 characters.').max(160),
  mobile: z.string().trim().min(7, 'Enter a valid mobile number.').max(24),
  date_of_birth: z.string().default(''),
  age_years: z.coerce.number().int().min(0).max(125).optional().or(z.literal('')),
  gender: z.string().min(1, 'Choose a gender value.'),
  address: z.string().max(1000).default(''),
  city: z.string().max(100).default(''),
  state: z.string().max(100).default('Maharashtra'),
  emergency_contact: z.string().max(24).default(''),
  blood_group: z.string().max(8).default(''),
  allergies: z.string().max(2000).default(''),
  medical_history: z.string().max(4000).default(''),
});
type PatientInput = z.input<typeof patientSchema>;
type PatientValues = z.output<typeof patientSchema>;
const initialValues: PatientInput = { full_name: '', mobile: '', date_of_birth: '', age_years: '', gender: '', address: '', city: '', state: 'Maharashtra', emergency_contact: '', blood_group: '', allergies: '', medical_history: '' };

export function PatientsPage() {
  const { user } = useAuth();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [offlineDrafts, setOfflineDrafts] = useState<PatientDraft<PatientInput>[]>([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [duplicateWarning, setDuplicateWarning] = useState<{ message: string; person: string } | null>(null);
  const [selected, setSelected] = useState<Patient | null>(null);
  const [hospital, setHospital] = useState<{ name: string; code: string; city: string; state: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [draftBusy, setDraftBusy] = useState(false);
  const [draftError, setDraftError] = useState('');
  const [draftNotice, setDraftNotice] = useState('');
  const [draftBeingSynced, setDraftBeingSynced] = useState<string | null>(null);
  const form = useForm<PatientInput, unknown, PatientValues>({ resolver: zodResolver(patientSchema), defaultValues: initialValues });

  async function load(term = query) {
    setLoading(true); setError('');
    try { const response = await api.get<Patient[]>('/patients', { params: { q: term } }); setPatients(response.data); }
    catch { setError('Could not load patients. Check the hospital server connection.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(''); }, []);
  useEffect(() => { const timer = window.setTimeout(() => void load(query), 250); return () => window.clearTimeout(timer); }, [query]);
  useEffect(() => {
    let active = true;
    api.get<{ name: string; code: string; city: string; state: string }>('/auth/hospital')
      .then((response) => { if (active) setHospital(response.data); })
      .catch(() => { if (active) setHospital(null); });
    return () => { active = false; };
  }, []);
  async function refreshOfflineDrafts() {
    if (!user) return;
    try { setOfflineDrafts(await listPatientDrafts<PatientInput>(user.id, user.hospital_id)); setDraftError(''); }
    catch { setDraftError('Encrypted drafts are unavailable on this browser. Any locked draft remains stored and unchanged.'); }
  }
  useEffect(() => { void refreshOfflineDrafts(); }, [user?.id, user?.hospital_id]);
  const countLabel = useMemo(() => `${patients.length} ${patients.length === 1 ? 'record' : 'records'}`, [patients.length]);

  async function saveOfflineDraft() {
    if (!user) return;
    setDraftBusy(true); setDraftError(''); setDraftNotice('');
    try { await savePatientDraft(user.id, user.hospital_id, form.getValues()); await refreshOfflineDrafts(); setDraftNotice('Draft encrypted on this browser. It is not a server patient record.'); }
    catch (err) { setDraftError(err instanceof Error ? err.message : 'Draft could not be encrypted in this browser.'); }
    finally { setDraftBusy(false); }
  }

  async function openOfflineDraft(draft: PatientDraft<PatientInput>) {
    form.reset(draft.payload); setDraftBeingSynced(draft.id); setFormOpen(true); setSelected(null); setDraftNotice('Review this local draft, then explicitly choose Create patient record to submit it online.');
  }

  async function removeOfflineDraft(id: string) {
    if (!user || !window.confirm('Delete this encrypted local draft from this browser?')) return;
    try { await deletePatientDraft(id, user.id, user.hospital_id); if (draftBeingSynced === id) setDraftBeingSynced(null); await refreshOfflineDrafts(); }
    catch { setDraftError('Draft could not be removed from local storage.'); }
  }

  async function create(values: PatientValues, allowDuplicate = false) {
    setSaving(true); setError(''); setDuplicateWarning(null);
    const payload = { ...values, date_of_birth: values.date_of_birth || null, age_years: values.age_years === '' ? null : values.age_years, allow_duplicate_phone: allowDuplicate };
    try {
      await api.post('/patients', payload);
      if (draftBeingSynced && user) {
        try { await deletePatientDraft(draftBeingSynced, user.id, user.hospital_id); setDraftBeingSynced(null); await refreshOfflineDrafts(); }
        catch { setDraftError('The patient was saved on the server, but the local draft could not be removed. Review it and remove it manually.'); }
      }
      form.reset(initialValues); setFormOpen(false); setDuplicateWarning(null); setDraftNotice('Patient record was saved by the hospital server.'); await load();
    } catch (err) {
      if (typeof err === 'object' && err !== null && 'response' in err) {
        const response = (err as { response?: { data?: { detail?: { code?: string; message?: string; possible_match?: { full_name?: string; uhid?: string } } | string } } }).response;
        const detail = response?.data?.detail;
        if (typeof detail === 'object' && detail?.code === 'duplicate_warning') {
          setDuplicateWarning({ message: detail.message || 'Possible duplicate record.', person: `${detail.possible_match?.full_name || 'Existing patient'} · ${detail.possible_match?.uhid || ''}` });
        } else if (typeof detail === 'string') setError(detail);
        else setError('Patient could not be saved. Check the form and try again.');
      } else setError('Patient could not be saved. Check the hospital server connection.');
    } finally { setSaving(false); }
  }

  const errors = form.formState.errors;
  return <div className="page-content">
    <PageHeading eyebrow="PATIENT SERVICES" title="Patients" description="A single, searchable register for every patient interaction." actions={<button className="button button-primary" onClick={() => { form.reset(initialValues); setDraftBeingSynced(null); setDraftNotice(''); setFormOpen(true); setSelected(null); }}><UserPlus size={16} /> Register patient</button>} />
    <section className="panel patient-panel"><div className="table-toolbar"><div className="table-search"><Search size={17} /><input aria-label="Search patients" placeholder="Search by name, UHID or mobile" value={query} onChange={(event) => setQuery(event.target.value)} /><kbd>⌘ K</kbd></div><div className="table-tools"><span className="record-count">{countLabel}</span><Link className="button button-quiet" to="/reports"><Download size={16} /> Reports</Link><button className="icon-button" aria-label="Patient list filters are not configured" title="Filters are not configured" disabled><Filter size={16} /></button></div></div>
      {error && <div className="inline-error"><ErrorNotice message={error} /></div>}
      {loading ? <LoadingState label="Loading patient register" /> : patients.length === 0 ? <EmptyState title={query ? 'No matching patients' : 'No patients yet'} body={query ? 'Try a different name, UHID or mobile number.' : 'Register the first patient to create a real record in this hospital database.'} icon={<UserPlus size={22} />} /> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Patient</th><th>UHID</th><th>Mobile</th><th>Age / gender</th><th>Registered</th><th><span className="sr-only">View profile</span></th></tr></thead><tbody>{patients.map((patient) => <tr key={patient.id} onClick={() => setSelected(patient)} className="clickable-row"><td><div className="patient-name-cell"><span className="patient-avatar">{patient.full_name.split(' ').slice(0, 2).map((word) => word[0]).join('').toUpperCase()}</span><span><strong>{patient.full_name}</strong>{patient.demo_record && <small className="demo-pill">DEMO</small>}</span></div></td><td><code className="uhid">{patient.uhid}</code></td><td>{patient.mobile}</td><td>{patient.age_years ?? '—'} <span className="muted-copy">/ {patient.gender.replace(/_/g, ' ')}</span></td><td>{new Date(patient.created_at).toLocaleDateString()}</td><td><ChevronRight size={16} className="row-chevron" /></td></tr>)}</tbody></table></div>}</section>

    <section className="panel section-panel offline-drafts-panel"><div className="section-heading"><div><div className="eyebrow">ENCRYPTED LOCAL DRAFTS</div><h2>Offline patient registration drafts <span className="count-badge">{offlineDrafts.length}</span></h2></div><button className="button button-secondary" onClick={() => void refreshOfflineDrafts()}>Refresh drafts</button></div><p>Drafts are encrypted in this browser and are not patient records until you review and submit them to the hospital server. No automatic synchronization occurs.</p>{draftError && <ErrorNotice message={draftError} />}{draftNotice && <div className="success-notice" role="status">{draftNotice}</div>}{offlineDrafts.length === 0 ? <EmptyState title="No local drafts" body="If the server is unavailable, start a form and save an encrypted draft on this browser." /> : <div className="stack-list">{offlineDrafts.map((draft) => <article className="queue-card" key={draft.id}><div><strong>{draft.payload.full_name || 'Incomplete patient registration'}</strong><small className="table-subtitle">{draft.payload.mobile || 'No mobile entered'} · saved {new Date(draft.createdAt).toLocaleString()}</small></div><div className="inline-payment"><button className="button button-primary" onClick={() => void openOfflineDraft(draft)}>Review & submit online</button><button className="button button-secondary" onClick={() => void removeOfflineDraft(draft.id)}>Delete local draft</button></div></article>)}</div>}</section>

    {formOpen && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setFormOpen(false); }}><section className="modal-card patient-modal" role="dialog" aria-modal="true" aria-labelledby="register-title"><div className="modal-head"><div><div className="eyebrow">NEW RECORD</div><h2 id="register-title">Register a patient</h2></div><button className="icon-button" aria-label="Close form" onClick={() => setFormOpen(false)}><X size={18} /></button></div><p className="muted-copy">Only collect details needed for care and hospital operations. UHID is assigned by the server.</p>{error && <ErrorNotice message={error} />}{duplicateWarning && <div className="duplicate-warning"><AlertTriangle size={19} /><div><strong>Possible duplicate</strong><p>{duplicateWarning.message}</p><small>{duplicateWarning.person}</small><button className="text-button" type="button" onClick={form.handleSubmit((values) => create(values, true))}>This is a different person — create a separate record</button></div></div>}
      <form className="form-grid" onSubmit={form.handleSubmit((values) => create(values))} noValidate>
        <label className="span-2">Full name<input {...form.register('full_name')} placeholder="Patient full name" autoComplete="name" /> <FieldError message={errors.full_name?.message} /></label>
        <label>Mobile number<input {...form.register('mobile')} type="tel" placeholder="+91 98xxxxxx00" autoComplete="tel" /><FieldError message={errors.mobile?.message} /></label>
        <label>Date of birth<input {...form.register('date_of_birth')} type="date" /><FieldError message={errors.date_of_birth?.message} /></label>
        <label>Age (years)<input {...form.register('age_years')} inputMode="numeric" type="number" min="0" max="125" placeholder="Age" /><FieldError message={errors.age_years?.message} /></label>
        <label>Gender<select {...form.register('gender')}><option value="">Select</option><option value="female">Female</option><option value="male">Male</option><option value="non_binary">Non-binary</option><option value="prefer_not_to_say">Prefer not to say</option></select><FieldError message={errors.gender?.message} /></label>
        <label>Blood group<select {...form.register('blood_group')}><option value="">Not recorded</option>{['A+','A-','B+','B-','AB+','AB-','O+','O-'].map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>City<input {...form.register('city')} placeholder="City" autoComplete="address-level2" /></label>
        <label>State<input {...form.register('state')} autoComplete="address-level1" /></label>
        <label className="span-2">Address<textarea {...form.register('address')} rows={2} placeholder="Street, area and postal code" autoComplete="street-address" /></label>
        <label className="span-2">Emergency contact<input {...form.register('emergency_contact')} type="tel" placeholder="Optional contact number" /></label>
        <label className="span-2">Known allergies<textarea {...form.register('allergies')} rows={2} placeholder="Record only information supplied or confirmed by the patient" /></label>
        <label className="span-2">Relevant medical history<textarea {...form.register('medical_history')} rows={2} placeholder="Optional summary" /></label>
        <div className="form-bottom span-2"><span>Phone matches only trigger a warning. Records are never merged automatically.</span><button className="button button-secondary" type="button" disabled={draftBusy} onClick={() => void saveOfflineDraft()}>{draftBusy ? 'Encrypting…' : 'Save encrypted offline draft'}</button><button className="button button-secondary" type="button" onClick={() => setFormOpen(false)}>Cancel</button><button className="button button-primary" disabled={saving}>{saving ? 'Saving…' : 'Create patient record'}</button></div>
      </form></section></div>}

    {selected && <>
      <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelected(null); }}>
        <section className="modal-card profile-modal" role="dialog" aria-modal="true" aria-labelledby="profile-title">
          <div className="modal-head"><div><div className="eyebrow">PATIENT PROFILE</div><h2 id="profile-title">{selected.full_name}</h2></div><button className="icon-button" aria-label="Close patient profile" onClick={() => setSelected(null)}><X size={18} /></button></div>
          <div className="profile-identity"><span className="patient-avatar large-avatar">{selected.full_name.split(' ').slice(0, 2).map((word) => word[0]).join('').toUpperCase()}</span><div><code className="uhid">{selected.uhid}</code><p>{selected.mobile}</p></div></div>
          <div className="profile-fields"><div><small>AGE / GENDER</small><strong>{selected.age_years ?? '—'} / {selected.gender.replace(/_/g, ' ')}</strong></div><div><small>LOCATION</small><strong>{[selected.city, selected.state].filter(Boolean).join(', ') || '—'}</strong></div><div><small>BLOOD GROUP</small><strong>{selected.blood_group || 'Not recorded'}</strong></div><div><small>EMERGENCY CONTACT</small><strong>{selected.emergency_contact || 'Not recorded'}</strong></div><div className="profile-wide"><small>ALLERGIES</small><strong>{selected.allergies || 'No allergy information recorded'}</strong></div><div className="profile-wide"><small>RELEVANT HISTORY</small><strong>{selected.medical_history || 'No history summary recorded'}</strong></div></div>
          <div className="profile-note">This patient information summary does not include visit notes, laboratory results, prescriptions or discharge instructions. Print those from their clinical workflow after review.</div>
          <div className="profile-actions no-print"><button className="button button-primary" onClick={() => window.print()}><Printer size={16} /> Print patient report</button></div>
        </section>
      </div>
      <article className="patient-print-report" aria-label="Printable patient information summary">
        <header className="patient-report-header">
          <div><h1>{hospital?.name || 'Hospital'}</h1><p>{[hospital?.city, hospital?.state].filter(Boolean).join(', ') || 'Hospital patient services'}{hospital?.code ? ` · ${hospital.code}` : ''}</p></div>
          <div className="patient-report-heading"><strong>Patient information summary</strong><span>Printed {new Date().toLocaleString()}</span></div>
        </header>
        {selected.demo_record && <div className="patient-report-demo">FICTIONAL DEMO RECORD — NOT FOR PATIENT CARE</div>}
        <h2>Patient details</h2>
        <dl className="patient-report-grid">
          <div><dt>Patient name</dt><dd>{selected.full_name}</dd></div>
          <div><dt>Hospital ID (UHID)</dt><dd>{selected.uhid}</dd></div>
          <div><dt>Mobile number</dt><dd>{selected.mobile || 'Not recorded'}</dd></div>
          <div><dt>Date of birth</dt><dd>{selected.date_of_birth ? new Date(`${selected.date_of_birth}T00:00:00`).toLocaleDateString() : 'Not recorded'}</dd></div>
          <div><dt>Age / gender</dt><dd>{selected.age_years ?? 'Not recorded'} / {selected.gender.replace(/_/g, ' ')}</dd></div>
          <div><dt>Blood group</dt><dd>{selected.blood_group || 'Not recorded'}</dd></div>
          <div className="patient-report-wide"><dt>Address</dt><dd>{[selected.address, selected.city, selected.state].filter(Boolean).join(', ') || 'Not recorded'}</dd></div>
          <div><dt>Emergency contact</dt><dd>{selected.emergency_contact || 'Not recorded'}</dd></div>
          <div><dt>Registered on</dt><dd>{new Date(selected.created_at).toLocaleDateString()}</dd></div>
        </dl>
        <h2>Health information on file</h2>
        <dl className="patient-report-grid patient-report-health">
          <div className="patient-report-wide"><dt>Allergies</dt><dd>{selected.allergies || 'No allergy information recorded'}</dd></div>
          <div className="patient-report-wide"><dt>Relevant medical history</dt><dd>{selected.medical_history || 'No history summary recorded'}</dd></div>
        </dl>
        <p className="patient-report-note">This document reproduces information in the patient registration record as of the print date. Confirm the details with the patient and a clinician. This is not a signed consultation, laboratory, prescription, discharge or medical fitness report.</p>
        <div className="patient-report-signatures"><div><span>Prepared by</span><strong>{user?.full_name || 'Hospital staff'}</strong></div><div><span>Clinician review / signature (if required)</span><i /></div></div>
        <footer>SmartCare HMS · Private patient information · Share only with the patient or an authorized representative</footer>
      </article>
    </>}
  </div>;
}


