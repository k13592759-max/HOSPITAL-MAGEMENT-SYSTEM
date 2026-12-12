import { useEffect, useMemo, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Activity, Check, ClipboardList, HeartPulse, Plus, RefreshCw, ShieldCheck } from 'lucide-react';
import { api } from '../lib/api';
import type { NursingTask, Vital } from '../types';
import { useAuth } from '../state/AuthContext';
import { EmptyState, ErrorNotice, FieldError, LoadingState, PageHeading } from '../components/Primitives';

type Inpatient = { admission_id: string; admission_number: string; patient_id: string; uhid: string; full_name: string; bed_id: string | null; status: string };
type NursingNote = { id: string; patient_id: string; admission_id: string | null; author_id: string; shift: string; note: string; created_at: string };
const vitalSchema = z.object({ systolic_mmhg: z.string(), diastolic_mmhg: z.string(), pulse_bpm: z.string(), temperature_c: z.string(), respiratory_rate: z.string(), oxygen_saturation: z.string(), height_cm: z.string(), weight_kg: z.string(), notes: z.string().max(2000) }).superRefine((value, context) => {
  const fields = ['systolic_mmhg','diastolic_mmhg','pulse_bpm','temperature_c','respiratory_rate','oxygen_saturation','height_cm','weight_kg'] as const;
  if (fields.every((field) => value[field] === '')) context.addIssue({ code: 'custom', path: ['systolic_mmhg'], message: 'Enter at least one observation.' });
  if ((value.systolic_mmhg === '') !== (value.diastolic_mmhg === '')) context.addIssue({ code: 'custom', path: ['diastolic_mmhg'], message: 'Enter both blood pressure values.' });
});
type VitalInput = z.input<typeof vitalSchema>;
type VitalForm = z.output<typeof vitalSchema>;
const noteSchema = z.object({ shift: z.enum(['day','evening','night']), note: z.string().trim().min(2, 'Enter a nursing note.').max(8000) });
type NoteInput = z.input<typeof noteSchema>;
type NoteForm = z.output<typeof noteSchema>;
const taskSchema = z.object({ title: z.string().trim().min(2, 'Enter a task name.').max(160), notes: z.string().max(2000) });
type TaskInput = z.input<typeof taskSchema>;
type TaskForm = z.output<typeof taskSchema>;
const blankVitals: VitalInput = { systolic_mmhg: '', diastolic_mmhg: '', pulse_bpm: '', temperature_c: '', respiratory_rate: '', oxygen_saturation: '', height_cm: '', weight_kg: '', notes: '' };
const allowedRoles = ['super_admin','hospital_admin','doctor','nurse'];
const toNumberOrNull = (value: string) => value === '' ? null : Number(value);

export function NursingPage() {
  const { user } = useAuth();
  const [queue, setQueue] = useState<Inpatient[]>([]);
  const [tasks, setTasks] = useState<NursingTask[]>([]);
  const [vitals, setVitals] = useState<Vital[]>([]);
  const [notes, setNotes] = useState<NursingNote[]>([]);
  const [selectedAdmission, setSelectedAdmission] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [medicationLabel, setMedicationLabel] = useState('');
  const [doseText, setDoseText] = useState('');
  const [medicationStatus, setMedicationStatus] = useState<'administered' | 'withheld'>('administered');
  const [medicationReason, setMedicationReason] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [showMedicationForm, setShowMedicationForm] = useState(false);
  const canConfirmMedication = user?.role === 'super_admin' || user?.role === 'hospital_admin' || user?.role === 'doctor' || user?.role === 'nurse' || user?.role === 'pharmacist';
  const selected = useMemo(() => queue.find((patient) => patient.admission_id === selectedAdmission), [queue, selectedAdmission]);
  const vitalForm = useForm<VitalInput, unknown, VitalForm>({ resolver: zodResolver(vitalSchema), defaultValues: blankVitals });
  const noteForm = useForm<NoteInput, unknown, NoteForm>({ resolver: zodResolver(noteSchema), defaultValues: { shift: 'day', note: '' } });
  const taskForm = useForm<TaskInput, unknown, TaskForm>({ resolver: zodResolver(taskSchema), defaultValues: { title: '', notes: '' } });

  async function load() {
    setLoading(true); setError('');
    try {
      const [queueResponse, taskResponse] = await Promise.all([api.get<Inpatient[]>('/nursing/queue'), api.get<NursingTask[]>('/nursing/tasks')]);
      setQueue(queueResponse.data); setTasks(taskResponse.data);
      if (!selectedAdmission && queueResponse.data[0]) setSelectedAdmission(queueResponse.data[0].admission_id);
    } catch { setError('Nursing data could not be loaded. Check your role and server connection.'); }
    finally { setLoading(false); }
  }
  async function loadPatientRecords(admission: Inpatient) {
    try {
      const [vitalResponse, noteResponse] = await Promise.all([api.get<Vital[]>('/nursing/vitals', { params: { patient_id: admission.patient_id } }), api.get<NursingNote[]>('/nursing/notes', { params: { patient_id: admission.patient_id } })]);
      setVitals(vitalResponse.data); setNotes(noteResponse.data);
    } catch { setError('Patient observations could not be loaded.'); }
  }
  useEffect(() => { if (user && allowedRoles.includes(user.role)) void load(); }, [user?.id]);
  useEffect(() => { if (selected) void loadPatientRecords(selected); else { setVitals([]); setNotes([]); } }, [selected?.admission_id]);

  async function saveVitals(values: VitalForm) {
    if (!selected) return;
    setSaving(true); setError('');
    try {
      await api.post('/nursing/vitals', { patient_id: selected.patient_id, admission_id: selected.admission_id, systolic_mmhg: toNumberOrNull(values.systolic_mmhg), diastolic_mmhg: toNumberOrNull(values.diastolic_mmhg), pulse_bpm: toNumberOrNull(values.pulse_bpm), temperature_c: values.temperature_c || null, respiratory_rate: toNumberOrNull(values.respiratory_rate), oxygen_saturation: toNumberOrNull(values.oxygen_saturation), height_cm: values.height_cm || null, weight_kg: values.weight_kg || null, notes: values.notes });
      vitalForm.reset(blankVitals); await loadPatientRecords(selected);
    } catch { setError('Observation was not saved. Check the ranges and confirm the right patient is selected.'); }
    finally { setSaving(false); }
  }
  async function addNursingNote(values: NoteForm) {
    if (!selected) return;
    setSaving(true); setError('');
    try { await api.post('/nursing/notes', { ...values, patient_id: selected.patient_id, admission_id: selected.admission_id }); noteForm.reset({ shift: 'day', note: '' }); await loadPatientRecords(selected); }
    catch { setError('Nursing note was not saved.'); }
    finally { setSaving(false); }
  }
  async function addTask(values: TaskForm) {
    if (!selected) return;
    setSaving(true); setError('');
    try { await api.post('/nursing/tasks', { ...values, patient_id: selected.patient_id, admission_id: selected.admission_id }); taskForm.reset({ title: '', notes: '' }); await load(); }
    catch { setError('Nursing task was not saved.'); }
    finally { setSaving(false); }
  }
  async function completeTask(task: NursingTask) {
    try { await api.patch(`/nursing/tasks/${task.id}`, { status: 'completed' }); await load(); }
    catch { setError('Task could not be completed. It may be assigned to another nurse.'); }
  }
  async function saveMedication(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !confirmed) { setError('Select an inpatient and explicitly confirm the medication record.'); return; }
    if (medicationStatus === 'administered' && !window.confirm('Confirm only if you personally administered this medicine after checking the authorized chart.')) return;
    setSaving(true); setError('');
    try {
      await api.post('/nursing/medication-administrations', { patient_id: selected.patient_id, admission_id: selected.admission_id, medication_label: medicationLabel, dose_text: doseText, status: medicationStatus, reason: medicationReason, confirmed: true });
      setMedicationLabel(''); setDoseText(''); setMedicationReason(''); setConfirmed(false); setShowMedicationForm(false);
    } catch { setError('Medication record was not saved. Only authorized roles can confirm it.'); }
    finally { setSaving(false); }
  }

  if (!user || !allowedRoles.includes(user.role)) return <div className="page-content"><PageHeading eyebrow="NURSING" title="Access restricted" description="Nursing records are available to nurses, doctors and hospital administrators." /></div>;
  const vitalErrors = vitalForm.formState.errors;
  return <div className="page-content">
    <PageHeading eyebrow="NURSING SERVICES" title="Nursing dashboard" description="Record observations, shift notes and care tasks with staff attribution and server timestamps." actions={<button className="button button-secondary" onClick={() => void load()}><RefreshCw size={16} /> Refresh</button>} />
    {error && <ErrorNotice message={error} />}
    <div className="nursing-disclaimer"><ShieldCheck size={16} /> Observations reflect staff-entered data. SmartCare does not diagnose or make treatment decisions.</div>
    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">ACTIVE IPD</div><h2>Assigned inpatient list <span className="count-badge">{queue.length}</span></h2></div></div>{loading ? <LoadingState label="Loading inpatient assignments" /> : queue.length === 0 ? <EmptyState title="No active inpatient stays" body="Patients with confirmed active admissions will appear here." icon={<HeartPulse size={22} />} /> : <div className="patient-select-list">{queue.map((item) => <button key={item.admission_id} className={`patient-select-card ${selectedAdmission === item.admission_id ? 'selected' : ''}`} onClick={() => setSelectedAdmission(item.admission_id)}><span className="patient-avatar">{item.full_name.split(' ').slice(0,2).map((part) => part[0]).join('').toUpperCase()}</span><span><strong>{item.full_name}</strong><small>{item.uhid} · {item.admission_number}</small></span><span className="patient-card-bed">{item.bed_id ? 'Inpatient' : 'Bed not assigned'}</span></button>)}</div>}</section>
    {selected && <>
      <div className="selected-patient-bar"><span className="patient-avatar">{selected.full_name.split(' ').slice(0,2).map((part) => part[0]).join('').toUpperCase()}</span><div><strong>{selected.full_name}</strong><small>{selected.uhid} · {selected.admission_number}</small></div><span className="status-pill status-active">Active stay</span></div>
      <div className="nursing-grid"><section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">PATIENT OBSERVATIONS</div><h2>Record vital signs</h2></div><Activity size={20} className="panel-muted-icon" /></div><form className="nursing-form-grid" onSubmit={vitalForm.handleSubmit(saveVitals)} noValidate><label>Systolic BP (mmHg)<input type="number" min="30" max="300" inputMode="numeric" {...vitalForm.register('systolic_mmhg')} placeholder="e.g. 120" /><FieldError message={vitalErrors.systolic_mmhg?.message} /></label><label>Diastolic BP (mmHg)<input type="number" min="20" max="200" inputMode="numeric" {...vitalForm.register('diastolic_mmhg')} placeholder="e.g. 80" /><FieldError message={vitalErrors.diastolic_mmhg?.message} /></label><label>Pulse (bpm)<input type="number" min="1" max="300" {...vitalForm.register('pulse_bpm')} /></label><label>Temperature (°C)<input type="number" min="25" max="45" step="0.01" {...vitalForm.register('temperature_c')} /></label><label>Respiratory rate<input type="number" min="1" max="100" {...vitalForm.register('respiratory_rate')} /></label><label>Oxygen saturation (%)<input type="number" min="1" max="100" {...vitalForm.register('oxygen_saturation')} /></label><label>Height (cm)<input type="number" min="20" max="250" step="0.01" {...vitalForm.register('height_cm')} /></label><label>Weight (kg)<input type="number" min="0.1" max="500" step="0.01" {...vitalForm.register('weight_kg')} /></label><label className="span-2">Notes<textarea rows={2} {...vitalForm.register('notes')} placeholder="Optional observation context" /></label><button className="button button-primary span-2" disabled={saving}>{saving ? 'Saving…' : 'Record observations'}</button></form></section>
      <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">OBSERVATION HISTORY</div><h2>Recent vitals</h2></div></div>{vitals.length === 0 ? <EmptyState title="No observations yet" body="Recorded vitals appear with the staff member and timestamp." icon={<HeartPulse size={22} />} /> : <div className="observations-list">{vitals.slice(0,6).map((vital) => <article className="observation-item" key={vital.id}><div className="observation-time">{new Date(vital.recorded_at).toLocaleString()}</div><div className="observation-values">{vital.systolic_mmhg !== null && <span>BP <b>{vital.systolic_mmhg}/{vital.diastolic_mmhg}</b></span>}{vital.pulse_bpm !== null && <span>Pulse <b>{vital.pulse_bpm}</b></span>}{vital.temperature_c && <span>Temp <b>{vital.temperature_c}°C</b></span>}{vital.oxygen_saturation !== null && <span>SpO₂ <b>{vital.oxygen_saturation}%</b></span>}{vital.respiratory_rate !== null && <span>RR <b>{vital.respiratory_rate}</b></span>}</div><small>Staff account: {vital.recorded_by.slice(0,8)}</small></article>)}</div>}</section></div>
      <div className="nursing-grid"><section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">SHIFT HANDOVER</div><h2>Add nursing note</h2></div></div><form className="compact-form" onSubmit={noteForm.handleSubmit(addNursingNote)}><label>Shift<select {...noteForm.register('shift')}><option value="day">Day</option><option value="evening">Evening</option><option value="night">Night</option></select></label><label>Note<textarea rows={3} {...noteForm.register('note')} placeholder="Staff-entered handover or care note" /></label><FieldError message={noteForm.formState.errors.note?.message} /><button className="button button-primary" disabled={saving}>Save nursing note</button></form><div className="note-history">{notes.slice(0,4).map((note) => <article key={note.id}><span className="staff-role-pill">{note.shift} shift</span><small>{new Date(note.created_at).toLocaleString()}</small><p>{note.note}</p></article>)}</div></section>
      <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">CARE PLAN</div><h2>Tasks</h2></div><ClipboardList size={20} className="panel-muted-icon" /></div><form className="compact-form task-form" onSubmit={taskForm.handleSubmit(addTask)}><label>Task<input {...taskForm.register('title')} placeholder="e.g. Recheck vital signs" /><FieldError message={taskForm.formState.errors.title?.message} /></label><label>Instructions<textarea rows={2} {...taskForm.register('notes')} placeholder="Optional instructions from staff" /></label><button className="button button-primary" disabled={saving}><Plus size={15} /> Add task</button></form><div className="task-list">{tasks.filter((task) => task.patient_id === selected.patient_id).map((task) => <div className={`task-row task-${task.status}`} key={task.id}><span className="task-check">{task.status === 'completed' ? <Check size={14} /> : <span />}</span><span><strong>{task.title}</strong><small>{task.notes || task.status}</small></span>{task.status === 'pending' && <button className="icon-button" aria-label={`Complete ${task.title}`} onClick={() => void completeTask(task)}><Check size={15} /></button>}</div>)}{tasks.every((task) => task.patient_id !== selected.patient_id) && <p className="quiet-empty">No care tasks have been recorded for this patient.</p>}</div></section></div>
      {canConfirmMedication && <section className="panel section-panel medication-panel"><div className="section-heading"><div><div className="eyebrow">MEDICATION RECORD</div><h2>Administration confirmation</h2><p>A medicine is never marked administered automatically. This records a human confirmation only.</p></div><ShieldCheck size={20} className="panel-muted-icon" /></div>{!showMedicationForm ? <button className="button button-secondary" onClick={() => setShowMedicationForm(true)}><Plus size={15} /> Record administration or withholding</button> : <form className="medication-form" onSubmit={saveMedication}><label>Medication label<input required minLength={2} maxLength={200} value={medicationLabel} onChange={(event) => setMedicationLabel(event.target.value)} /></label><label>Dose as shown in chart<input required maxLength={120} value={doseText} onChange={(event) => setDoseText(event.target.value)} /></label><label>Outcome<select value={medicationStatus} onChange={(event) => setMedicationStatus(event.target.value as 'administered' | 'withheld')}><option value="administered">Administered by me</option><option value="withheld">Withheld</option></select></label><label>Reason / note<input maxLength={1000} value={medicationReason} onChange={(event) => setMedicationReason(event.target.value)} /></label><label className="confirmation-check"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /> I confirm this record reflects my direct, authorized action.</label><div className="form-bottom"><button type="button" className="button button-secondary" onClick={() => setShowMedicationForm(false)}>Cancel</button><button className="button button-primary" disabled={saving || !confirmed}>{saving ? 'Saving…' : 'Save confirmed record'}</button></div></form>}</section>}
    </>}
  </div>;
}

