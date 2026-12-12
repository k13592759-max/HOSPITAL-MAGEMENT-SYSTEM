import { useEffect, useMemo, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { CalendarPlus, ClipboardCheck, Clock3, RefreshCw, Stethoscope } from 'lucide-react';
import { api } from '../lib/api';
import type { Appointment, Department, Patient, Staff } from '../types';
import { EmptyState, ErrorNotice, FieldError, LoadingState, PageHeading } from '../components/Primitives';
import { useAuth } from '../state/AuthContext';

const visitSchema = z.object({ patient_id: z.string().min(1, 'Select a patient.'), department_id: z.string().min(1, 'Select a department.'), doctor_id: z.string().optional(), service_date: z.string().min(1, 'Choose a visit date.'), visit_type: z.enum(['walk_in', 'appointment']), reason: z.string().max(2000).default('') });
type VisitInput = z.input<typeof visitSchema>;
type VisitForm = z.output<typeof visitSchema>;
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const statusLabel: Record<Appointment['status'], string> = { scheduled: 'Scheduled', waiting: 'Waiting', in_consultation: 'In consultation', completed: 'Completed', cancelled: 'Cancelled' };

export function OpdPage() {
  const { user } = useAuth();
  const [queue, setQueue] = useState<Appointment[]>([]);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [day, setDay] = useState(today());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const form = useForm<VisitInput, unknown, VisitForm>({ resolver: zodResolver(visitSchema), defaultValues: { patient_id: '', department_id: '', doctor_id: '', service_date: today(), visit_type: 'walk_in', reason: '' } });
  const doctors = useMemo(() => staff.filter((person) => person.role === 'doctor'), [staff]);
  const canConsult = user?.role === 'doctor' || user?.role === 'hospital_admin' || user?.role === 'super_admin';

  async function load() {
    setLoading(true); setError('');
    try {
      const [queueResponse, patientResponse, departmentResponse, staffResponse] = await Promise.all([
        api.get<Appointment[]>('/opd/queue', { params: { service_date: day } }), api.get<Patient[]>('/patients', { params: { limit: 100 } }), api.get<Department[]>('/setup/departments'), api.get<Staff[]>('/setup/staff'),
      ]);
      setQueue(queueResponse.data); setPatients(patientResponse.data); setDepartments(departmentResponse.data); setStaff(staffResponse.data);
    } catch { setError('OPD data could not be loaded. Confirm that the server is running and your role has access.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [day]);

  async function addVisit(values: VisitForm) {
    setSaving(true); setError('');
    try {
      await api.post('/opd/appointments', { ...values, doctor_id: values.doctor_id || null });
      form.reset({ patient_id: '', department_id: values.department_id, doctor_id: '', service_date: values.service_date, visit_type: 'walk_in', reason: '' });
      setDay(values.service_date); await load();
    } catch { setError('Could not register this OPD visit. Check the selected patient and department.'); }
    finally { setSaving(false); }
  }

  async function updateVisit(id: string, status: Appointment['status'], note?: string) {
    setError('');
    try { await api.patch(`/opd/appointments/${id}`, { status, ...(note ? { consultation_note: note } : {}) }); await load(); }
    catch { setError('This visit could not be updated. Confirm your doctor permissions and retry.'); }
  }

  const counts = useMemo(() => ({ waiting: queue.filter((item) => item.status === 'waiting' || item.status === 'scheduled').length, inConsultation: queue.filter((item) => item.status === 'in_consultation').length, completed: queue.filter((item) => item.status === 'completed').length }), [queue]);
  const errors = form.formState.errors;
  return <div className="page-content">
    <PageHeading eyebrow="OUTPATIENT DEPARTMENT" title="OPD & appointments" description="Register visits, generate daily tokens and move the consultation queue forward." actions={<button className="button button-secondary" onClick={() => void load()}><RefreshCw size={16} /> Refresh queue</button>} />
    {error && <ErrorNotice message={error} />}
    <div className="opd-summary"><div className="opd-mini"><span className="mini-icon mini-amber"><Clock3 size={17} /></span><span><strong>{counts.waiting}</strong><small>Waiting</small></span></div><div className="opd-mini"><span className="mini-icon mini-blue"><Stethoscope size={17} /></span><span><strong>{counts.inConsultation}</strong><small>In consultation</small></span></div><div className="opd-mini"><span className="mini-icon mini-green"><ClipboardCheck size={17} /></span><span><strong>{counts.completed}</strong><small>Completed</small></span></div><label className="queue-date">Queue date<input type="date" value={day} onChange={(event) => setDay(event.target.value)} /></label></div>
    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">FRONT DESK</div><h2>Register a visit</h2><p>Create a walk-in or scheduled encounter. The server assigns the next department token.</p></div><CalendarPlus size={21} className="panel-muted-icon" /></div>
      <form className="visit-form" onSubmit={form.handleSubmit(addVisit)} noValidate>
        <label>Patient<select {...form.register('patient_id')}><option value="">Choose patient</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.uhid} · {p.full_name} · {p.mobile}</option>)}</select><FieldError message={errors.patient_id?.message} /></label>
        <label>Department<select {...form.register('department_id')}><option value="">Choose department</option>{departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><FieldError message={errors.department_id?.message} /></label>
        <label>Doctor (optional)<select {...form.register('doctor_id')}><option value="">Assign later</option>{doctors.map((doctor) => <option key={doctor.id} value={doctor.id}>{doctor.full_name}</option>)}</select></label>
        <label>Visit date<input type="date" {...form.register('service_date')} /><FieldError message={errors.service_date?.message} /></label>
        <label>Visit type<select {...form.register('visit_type')}><option value="walk_in">Walk-in</option><option value="appointment">Appointment</option></select></label>
        <label className="visit-reason">Reason for visit<input {...form.register('reason')} placeholder="Optional note from patient" /><FieldError message={errors.reason?.message} /></label>
        <button className="button button-primary visit-submit" disabled={saving || departments.length === 0}>{saving ? 'Registering…' : 'Add to queue'}</button>
      </form>{departments.length === 0 && <div className="inline-hint">Create at least one department in Hospital setup before registering a visit.</div>}
    </section>
    <section className="panel section-panel queue-panel"><div className="section-heading"><div><div className="eyebrow">LIVE QUEUE</div><h2>Visit queue <span className="count-badge">{queue.length}</span></h2></div><span className="queue-day-label">{new Date(`${day}T00:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</span></div>
      {loading ? <LoadingState label="Loading OPD queue" /> : queue.length === 0 ? <EmptyState title="Queue is clear" body="Visits registered for this date will show here with their department token." icon={<ClipboardCheck size={22} />} /> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Token</th><th>Patient</th><th>Department</th><th>Doctor</th><th>Status</th><th>Next step</th></tr></thead><tbody>{queue.map((item) => <tr key={item.id}><td><span className="token-badge">{String(item.token_number).padStart(2, '0')}</span></td><td><strong>{item.patient.full_name}</strong><small className="table-subline">{item.patient.uhid}</small></td><td>{item.department.name}</td><td>{staff.find((person) => person.id === item.doctor_id)?.full_name || 'Unassigned'}</td><td><span className={`status-pill status-${item.status}`}>{statusLabel[item.status]}</span></td><td>{canConsult && (item.status === 'waiting' || item.status === 'scheduled') && <button className="button button-small button-secondary" onClick={() => void updateVisit(item.id, 'in_consultation')}>Start consult</button>}{canConsult && item.status === 'in_consultation' && <div className="visit-note-editor"><textarea aria-label={`Consultation note for ${item.patient.full_name}`} rows={2} maxLength={8000} placeholder="Doctor-entered consultation note" value={notes[item.id] ?? item.consultation_note} onChange={(event) => setNotes((current) => ({ ...current, [item.id]: event.target.value }))} /><button className="button button-small button-primary" onClick={() => void updateVisit(item.id, 'completed', notes[item.id] ?? item.consultation_note)}>Save & complete</button></div>}{!canConsult && <span className="muted-copy">Doctor workflow</span>}</td></tr>)}</tbody></table></div>}
    </section>
  </div>;
}

