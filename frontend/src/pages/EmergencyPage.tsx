import { useEffect, useMemo, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { AlertTriangle, ArrowRightLeft, RefreshCw, Siren } from 'lucide-react';
import { api } from '../lib/api';
import type { Admission, EmergencyCase, Patient, Staff } from '../types';
import { useAuth } from '../state/AuthContext';
import { EmptyState, ErrorNotice, FieldError, LoadingState, PageHeading } from '../components/Primitives';

const intakeSchema = z.object({ patient_id: z.string(), patient_name_reported: z.string().trim().min(2).max(160), mobile_reported: z.string().max(24), chief_complaint: z.string().trim().min(2, 'Enter the reported reason for arrival.').max(3000) });
type IntakeInput = z.input<typeof intakeSchema>;
type IntakeForm = z.output<typeof intakeSchema>;
const triageChoices = ['unassigned', 'red', 'orange', 'yellow', 'green'] as const;
const canUseEmergency = ['super_admin', 'hospital_admin', 'receptionist', 'doctor', 'nurse'];
const canClose = ['super_admin', 'hospital_admin', 'doctor'];
const dateTime = (value: string) => new Date(value).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });

export function EmergencyPage() {
  const { user } = useAuth();
  const [cases, setCases] = useState<EmergencyCase[]>([]);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [triageByCase, setTriageByCase] = useState<Record<string, EmergencyCase['triage_category']>>({});
  const [patientByCase, setPatientByCase] = useState<Record<string, string>>({});
  const [doctorByCase, setDoctorByCase] = useState<Record<string, string>>({});
  const [nurseByCase, setNurseByCase] = useState<Record<string, string>>({});
  const [noteByCase, setNoteByCase] = useState<Record<string, string>>({});
  const form = useForm<IntakeInput, unknown, IntakeForm>({ resolver: zodResolver(intakeSchema), defaultValues: { patient_id: '', patient_name_reported: '', mobile_reported: '', chief_complaint: '' } });
  const canTriage = ['super_admin', 'hospital_admin', 'doctor', 'nurse'].includes(user?.role || '');
  const doctors = useMemo(() => staff.filter((item) => item.role === 'doctor'), [staff]);
  const nurses = useMemo(() => staff.filter((item) => item.role === 'nurse'), [staff]);

  async function load() {
    setLoading(true); setError('');
    try {
      const [caseResponse, patientResponse, staffResponse, admissionResponse] = await Promise.all([
        api.get<EmergencyCase[]>('/emergency/cases'), api.get<Patient[]>('/patients', { params: { limit: 100 } }), api.get<Staff[]>('/setup/staff'), api.get<Admission[]>('/ipd/admissions'),
      ]);
      setCases(caseResponse.data); setPatients(patientResponse.data); setStaff(staffResponse.data); setAdmissions(admissionResponse.data);
    } catch { setError('Emergency cases could not be loaded. Check your role and hospital server.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { if (user && canUseEmergency.includes(user.role)) void load(); }, [user?.id]);

  async function register(values: IntakeForm) {
    setSaving(true); setError('');
    try {
      const selectedPatient = patients.find((patient) => patient.id === values.patient_id);
      await api.post('/emergency/cases', { ...values, patient_id: values.patient_id || null, patient_name_reported: selectedPatient?.full_name || values.patient_name_reported, mobile_reported: selectedPatient?.mobile || values.mobile_reported });
      form.reset({ patient_id: '', patient_name_reported: '', mobile_reported: '', chief_complaint: '' }); await load();
    } catch { setError('Emergency registration failed. Check the patient details and reported complaint.'); }
    finally { setSaving(false); }
  }

  async function saveCase(item: EmergencyCase) {
    const patientId = patientByCase[item.id] || item.patient_id || '';
    const doctorId = doctorByCase[item.id] ?? item.assigned_doctor_id ?? '';
    const nurseId = nurseByCase[item.id] ?? item.assigned_nurse_id ?? '';
    const note = noteByCase[item.id] ?? item.emergency_notes;
    try {
      await api.patch(`/emergency/cases/${item.id}`, {
        ...(triageByCase[item.id] ? { triage_category: triageByCase[item.id] } : {}),
        ...(patientId ? { patient_id: patientId } : {}),
        assigned_doctor_id: doctorId || null,
        assigned_nurse_id: nurseId || null,
        emergency_notes: note || '',
      });
      await load();
    } catch { setError('Clinical update was not saved. Check that the patient and assigned staff belong to this hospital.'); }
  }

  async function closeCase(item: EmergencyCase, disposition: 'discharged' | 'referred') {
    const note = window.prompt(`Enter the ${disposition === 'referred' ? 'referral' : 'closure'} note. This will close the emergency case.`);
    if (!note) return;
    try { await api.post(`/emergency/cases/${item.id}/close`, { disposition, note }); await load(); }
    catch { setError('The case could not be closed. A clinician or administrator must complete this action.'); }
  }

  async function convert(item: EmergencyCase, admissionId: string) {
    if (!window.confirm(`Convert ${item.case_number} to the selected active IPD admission?`)) return;
    try { await api.post(`/emergency/cases/${item.id}/convert`, { admission_id: admissionId }); await load(); }
    catch { setError('Emergency-to-IPD conversion was not saved. Verify that the admission belongs to this patient.'); }
  }

  if (!user || !canUseEmergency.includes(user.role)) return <div className="page-content"><PageHeading eyebrow="EMERGENCY" title="Access restricted" description="Emergency intake is available to reception, nursing, doctor and administrator roles." /></div>;
  const errors = form.formState.errors;
  return <div className="page-content">
    <PageHeading eyebrow="EMERGENCY DEPARTMENT" title="Emergency intake" description="Register arrivals quickly. Triage remains a clinical staff decision and is never generated by software." actions={<button className="button button-secondary" onClick={() => void load()}><RefreshCw size={16} /> Refresh</button>} />
    {error && <ErrorNotice message={error} />}
    <div className="emergency-safety"><AlertTriangle size={17} /><span>Software does not determine urgency. A qualified clinician must assess and set the triage category.</span></div>
    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">ARRIVAL DESK</div><h2>Register an emergency case</h2><p>Use a known patient record when available; unidentified arrivals can be registered for follow-up.</p></div><Siren size={21} className="panel-muted-icon" /></div>
      <form className="emergency-form" onSubmit={form.handleSubmit(register)} noValidate><label>Known patient (optional)<select {...form.register('patient_id')}><option value="">New or unidentified arrival</option>{patients.map((patient) => <option key={patient.id} value={patient.id}>{patient.uhid} · {patient.full_name}</option>)}</select></label><label>Reported patient name<input {...form.register('patient_name_reported')} placeholder="Name as reported" /><FieldError message={errors.patient_name_reported?.message} /></label><label>Mobile (optional)<input type="tel" {...form.register('mobile_reported')} placeholder="Contact number" /></label><label className="span-2">Chief complaint (reported)<textarea rows={2} {...form.register('chief_complaint')} placeholder="Record the reported complaint; clinician documents assessment separately" /><FieldError message={errors.chief_complaint?.message} /></label><button className="button button-primary" disabled={saving}>{saving ? 'Registering…' : 'Register arrival'}</button></form>
    </section>
    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">ACTIVE CASES</div><h2>Emergency board <span className="count-badge">{cases.length}</span></h2></div></div>
      {loading ? <LoadingState label="Loading emergency board" /> : cases.length === 0 ? <EmptyState title="No active cases" body="New arrivals will appear here for staff assessment and assignment." icon={<Siren size={22} />} /> : <div className="emergency-list">{cases.map((item) => { const matchedAdmissions = admissions.filter((a) => a.patient_id === item.patient_id && (a.status === 'active' || a.status === 'discharge_planning')); return <article className={`emergency-case triage-${item.triage_category}`} key={item.id}><div className="emergency-case-head"><span className="case-mark"><Siren size={17} /></span><div className="case-title"><strong>{item.patient_name_reported}</strong><small>{item.case_number} · Arrived {dateTime(item.arrival_at)} · {item.mobile_reported || 'No mobile recorded'}</small></div><span className={`triage-pill triage-pill-${item.triage_category}`}>{item.triage_category === 'unassigned' ? 'Not triaged' : item.triage_category}</span></div><div className="case-complaint"><small>REPORTED COMPLAINT</small><p>{item.chief_complaint}</p></div>{canTriage && <div className="case-controls"><label>Triage (staff assessed)<select aria-label={`Triage category for ${item.case_number}`} value={triageByCase[item.id] ?? item.triage_category} onChange={(event) => setTriageByCase((current) => ({ ...current, [item.id]: event.target.value as EmergencyCase['triage_category'] }))}>{triageChoices.map((choice) => <option key={choice} value={choice}>{choice === 'unassigned' ? 'Not assessed' : choice}</option>)}</select></label><label>Link patient<select aria-label={`Link patient record for ${item.case_number}`} value={patientByCase[item.id] ?? item.patient_id ?? ''} onChange={(event) => setPatientByCase((current) => ({ ...current, [item.id]: event.target.value }))}><option value="">Unidentified / not linked</option>{patients.map((patient) => <option key={patient.id} value={patient.id}>{patient.uhid} · {patient.full_name}</option>)}</select></label><label>Assigned doctor<select value={doctorByCase[item.id] ?? item.assigned_doctor_id ?? ''} onChange={(event) => setDoctorByCase((current) => ({ ...current, [item.id]: event.target.value }))}><option value="">Unassigned</option>{doctors.map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}</select></label><label>Assigned nurse<select value={nurseByCase[item.id] ?? item.assigned_nurse_id ?? ''} onChange={(event) => setNurseByCase((current) => ({ ...current, [item.id]: event.target.value }))}><option value="">Unassigned</option>{nurses.map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}</select></label><label className="case-note-field">Emergency notes<textarea rows={2} maxLength={8000} value={noteByCase[item.id] ?? item.emergency_notes} onChange={(event) => setNoteByCase((current) => ({ ...current, [item.id]: event.target.value }))} placeholder="Staff-entered notes" /></label><button className="button button-secondary" onClick={() => void saveCase(item)}>Save assessment</button></div>}{canClose.includes(user.role) && <div className="case-actions">{matchedAdmissions.map((admission) => <button key={admission.id} className="button button-small button-secondary" onClick={() => void convert(item, admission.id)}><ArrowRightLeft size={14} /> Convert to {admission.admission_number}</button>)}<button className="text-button" onClick={() => void closeCase(item, 'referred')}>Close as referred</button><button className="text-button" onClick={() => void closeCase(item, 'discharged')}>Close as discharged</button></div>}</article>; })}</div>}
    </section>
  </div>;
}

