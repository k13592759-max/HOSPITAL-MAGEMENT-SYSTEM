import { useEffect, useMemo, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { BedDouble, DoorOpen, Plus, RefreshCw, UserRoundPlus } from 'lucide-react';
import { api } from '../lib/api';
import type { Admission, Bed, Department, Patient, Ward } from '../types';
import { EmptyState, ErrorNotice, FieldError, LoadingState, PageHeading } from '../components/Primitives';
import { useAuth } from '../state/AuthContext';

const wardSchema = z.object({ name: z.string().trim().min(2).max(100), ward_type: z.string().min(2), bed_daily_charge_paise: z.coerce.number().int().min(0).max(100000000) });
const bedSchema = z.object({ ward_id: z.string().min(1, 'Choose a ward.'), bed_number: z.string().trim().min(1).max(32), bed_daily_charge_paise: z.coerce.number().int().min(0).max(100000000) });
const admissionSchema = z.object({ patient_id: z.string().min(1, 'Select a patient.'), department_id: z.string().min(1, 'Select a department.'), bed_id: z.string().min(1, 'Select an available bed.'), admission_reason: z.string().max(3000), provisional_diagnosis: z.string().max(3000), referring_doctor: z.string().max(160) });
type WardInput = z.input<typeof wardSchema>;
type WardForm = z.output<typeof wardSchema>;
type BedInput = z.input<typeof bedSchema>;
type BedForm = z.output<typeof bedSchema>;
type AdmissionForm = z.infer<typeof admissionSchema>;
const isAdmin = (role?: string) => role === 'hospital_admin' || role === 'super_admin';

export function IpdPage() {
  const { user } = useAuth();
  const [wards, setWards] = useState<Ward[]>([]);
  const [beds, setBeds] = useState<Bed[]>([]);
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [transferTargets, setTransferTargets] = useState<Record<string, string>>({});
  const admin = isAdmin(user?.role);
  const canApproveDischarge = admin || user?.role === 'doctor';
  const canFinalizeDischarge = admin || user?.role === 'billing_executive';
  const wardForm = useForm<WardInput, unknown, WardForm>({ resolver: zodResolver(wardSchema), defaultValues: { name: '', ward_type: 'General Ward', bed_daily_charge_paise: 0 } });
  const bedForm = useForm<BedInput, unknown, BedForm>({ resolver: zodResolver(bedSchema), defaultValues: { ward_id: '', bed_number: '', bed_daily_charge_paise: 0 } });
  const admissionForm = useForm<AdmissionForm>({ resolver: zodResolver(admissionSchema), defaultValues: { patient_id: '', department_id: '', bed_id: '', admission_reason: '', provisional_diagnosis: '', referring_doctor: '' } });
  const availableBeds = useMemo(() => beds.filter((bed) => bed.status === 'available'), [beds]);
  const wardName = (id: string) => wards.find((ward) => ward.id === id)?.name || 'Ward';

  async function load() {
    setLoading(true); setError('');
    try {
      const [wardResponse, bedResponse, admissionResponse, patientResponse, departmentResponse] = await Promise.all([
        api.get<Ward[]>('/ipd/wards'), api.get<Bed[]>('/ipd/beds'), api.get<Admission[]>('/ipd/admissions'), api.get<Patient[]>('/patients', { params: { limit: 100 } }), api.get<Department[]>('/setup/departments'),
      ]);
      setWards(wardResponse.data); setBeds(bedResponse.data); setAdmissions(admissionResponse.data); setPatients(patientResponse.data); setDepartments(departmentResponse.data);
    } catch { setError('Inpatient data could not be loaded. Check the server and your account permissions.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);

  async function saveWard(values: WardForm) {
    setSaving(true); setError('');
    try { await api.post('/ipd/wards', { ...values, bed_daily_charge_paise: Math.round(values.bed_daily_charge_paise * 100) }); wardForm.reset({ name: '', ward_type: 'General Ward', bed_daily_charge_paise: 0 }); await load(); }
    catch { setError('Could not create ward. Ward names must be unique in this hospital.'); }
    finally { setSaving(false); }
  }
  async function saveBed(values: BedForm) {
    setSaving(true); setError('');
    try { await api.post('/ipd/beds', { ...values, bed_daily_charge_paise: Math.round(values.bed_daily_charge_paise * 100) }); bedForm.reset({ ward_id: values.ward_id, bed_number: '', bed_daily_charge_paise: 0 }); await load(); }
    catch { setError('Could not create bed. Check its ward and unique bed number.'); }
    finally { setSaving(false); }
  }
  async function admit(values: AdmissionForm) {
    setSaving(true); setError('');
    try { await api.post('/ipd/admissions', values); admissionForm.reset({ patient_id: '', department_id: '', bed_id: '', admission_reason: '', provisional_diagnosis: '', referring_doctor: '' }); await load(); }
    catch { setError('Admission was not saved. The bed may have been allocated to another patient; refresh and choose an available bed.'); }
    finally { setSaving(false); }
  }
  async function sendToCleaning(admissionId: string) {
    const reason = window.prompt('Reason for releasing this bed to cleaning (for example: patient transfer).');
    if (!reason) return;
    try { await api.post(`/ipd/admissions/${admissionId}/release-bed`, { reason }); await load(); }
    catch { setError('Bed could not be released. Check the current admission and refresh.'); }
  }
  async function transfer(admissionId: string) {
    const newBedId = transferTargets[admissionId];
    if (!newBedId) return;
    const reason = window.prompt('Reason for bed transfer:');
    if (!reason) return;
    try { await api.post(`/ipd/admissions/${admissionId}/transfer`, { new_bed_id: newBedId, reason }); await load(); }
    catch { setError('Bed transfer was not saved. Use an available bed from this hospital and refresh.'); }
  }
  async function markBedAvailable(bedId: string) {
    try { await api.patch(`/ipd/beds/${bedId}/status`, { status: 'available' }); await load(); }
    catch { setError('Bed status was not changed. Confirm the bed has no active allocation.'); }
  }

  async function requestDischarge(admissionId: string) {
    const summary = window.prompt('Enter the clinician-authored discharge summary (minimum 10 characters).');
    if (!summary || summary.trim().length < 10 || !window.confirm('Confirm that the treating clinician reviewed and approved discharge planning?')) return;
    setError('');
    try { await api.post(`/ipd/admissions/${admissionId}/request-discharge`, { clinical_summary: summary.trim(), clinician_confirmed: true }); await load(); }
    catch { setError('Discharge planning was not saved. The assigned treating doctor or an administrator must approve it.'); }
  }

  async function finalizeDischarge(admissionId: string) {
    if (!window.confirm('Confirm billing clearance. The server will check all admission invoices before discharge and bed release.')) return;
    setError('');
    try { await api.post(`/ipd/admissions/${admissionId}/discharge`, { billing_confirmed: true }); await load(); }
    catch { setError('Discharge could not be finalized. Confirm clinician approval and settle all issued admission invoices.'); }
  }

  const admissionErrors = admissionForm.formState.errors;
  return <div className="page-content">
    <PageHeading eyebrow="INPATIENT DEPARTMENT" title="IPD & bed management" description="Track ward capacity and allocate beds through a server-confirmed admission workflow." actions={<button className="button button-secondary" onClick={() => void load()}><RefreshCw size={16} /> Refresh</button>} />
    {error && <ErrorNotice message={error} />}
    <div className="ipd-summary"><div><span>Configured beds</span><strong>{beds.length}</strong></div><div><span>Available now</span><strong className="green-number">{availableBeds.length}</strong></div><div><span>Occupied</span><strong className="blue-number">{beds.filter((bed) => bed.status === 'occupied').length}</strong></div><div><span>Active admissions</span><strong>{admissions.filter((item) => item.status === 'active' || item.status === 'discharge_planning').length}</strong></div></div>
    {admin && <div className="setup-grid"><section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">CAPACITY SETUP</div><h2>Create a ward</h2></div><DoorOpen size={20} className="panel-muted-icon" /></div><form className="compact-form" onSubmit={wardForm.handleSubmit(saveWard)}><label>Ward name<input {...wardForm.register('name')} placeholder="e.g. General Ward A" /></label><FieldError message={wardForm.formState.errors.name?.message} /><label>Ward type<select {...wardForm.register('ward_type')}>{['General Ward','Private Ward','Semi-Private Ward','ICU','NICU','PICU','Emergency','Maternity'].map((value) => <option key={value}>{value}</option>)}</select></label><label>Daily bed charge (₹)<input type="number" min="0" {...wardForm.register('bed_daily_charge_paise', { valueAsNumber: true })} /></label><button className="button button-primary" disabled={saving}><Plus size={16} /> Add ward</button></form></section>
      <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">BED SETUP</div><h2>Add a bed</h2></div><BedDouble size={20} className="panel-muted-icon" /></div><form className="compact-form" onSubmit={bedForm.handleSubmit(saveBed)}><label>Ward<select {...bedForm.register('ward_id')}><option value="">Choose ward</option>{wards.map((ward) => <option key={ward.id} value={ward.id}>{ward.name}</option>)}</select></label><FieldError message={bedForm.formState.errors.ward_id?.message} /><label>Bed number<input {...bedForm.register('bed_number')} placeholder="e.g. A-12" /></label><FieldError message={bedForm.formState.errors.bed_number?.message} /><label>Daily charge (₹)<input type="number" min="0" {...bedForm.register('bed_daily_charge_paise', { valueAsNumber: true })} /></label><button className="button button-primary" disabled={saving || wards.length === 0}><Plus size={16} /> Add bed</button></form></section></div>}

    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">ADMISSION DESK</div><h2>Admit a patient</h2><p>Bed allocation uses an atomic server update and a database uniqueness constraint.</p></div><UserRoundPlus size={21} className="panel-muted-icon" /></div><form className="admission-form" onSubmit={admissionForm.handleSubmit(admit)} noValidate><label>Patient<select {...admissionForm.register('patient_id')}><option value="">Choose patient</option>{patients.map((patient) => <option key={patient.id} value={patient.id}>{patient.uhid} · {patient.full_name}</option>)}</select><FieldError message={admissionErrors.patient_id?.message} /></label><label>Department<select {...admissionForm.register('department_id')}><option value="">Choose department</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select><FieldError message={admissionErrors.department_id?.message} /></label><label>Available bed<select {...admissionForm.register('bed_id')}><option value="">Choose available bed</option>{availableBeds.map((bed) => <option key={bed.id} value={bed.id}>{wardName(bed.ward_id)} · {bed.bed_number}</option>)}</select><FieldError message={admissionErrors.bed_id?.message} /></label><label>Referring doctor<input {...admissionForm.register('referring_doctor')} placeholder="Optional" /></label><label className="span-2">Admission reason<textarea rows={2} {...admissionForm.register('admission_reason')} placeholder="Reason provided by the care team" /></label><label className="span-2">Provisional diagnosis<textarea rows={2} {...admissionForm.register('provisional_diagnosis')} placeholder="Clinician-entered provisional diagnosis" /></label><div className="form-bottom span-2"><span>Admission creates an active inpatient record and reserves the selected bed.</span><button className="button button-primary" disabled={saving || availableBeds.length === 0 || patients.length === 0 || departments.length === 0}>{saving ? 'Saving…' : 'Confirm admission'}</button></div></form>{availableBeds.length === 0 && <div className="inline-hint">No beds are available. Configure capacity or mark a bed available after cleaning.</div>}</section>

    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">CURRENT CAPACITY</div><h2>Bed board</h2></div><span className="count-badge">{beds.length}</span></div>{loading ? <LoadingState label="Loading bed board" /> : beds.length === 0 ? <EmptyState title="No beds configured" body={admin ? 'Create a ward and add beds above to start tracking capacity.' : 'Ask a hospital administrator to configure wards and beds.'} icon={<BedDouble size={22} />} /> : <div className="bed-grid">{beds.map((bed) => <article className={`bed-card bed-${bed.status}`} key={bed.id}><div className="bed-card-top"><span className="bed-card-icon"><BedDouble size={18} /></span><span className={`status-pill status-${bed.status}`}>{bed.status.replace(/_/g, ' ')}</span></div><strong>{bed.bed_number}</strong><small>{wardName(bed.ward_id)}</small>{admin && bed.status === 'cleaning' && <button className="text-button" onClick={() => void markBedAvailable(bed.id)}>Mark ready</button>}</article>)}</div>}</section>

    <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">ADMISSION HISTORY</div><h2>Inpatient stays <span className="count-badge">{admissions.length}</span></h2></div></div>{loading ? <LoadingState /> : admissions.length === 0 ? <EmptyState title="No admissions yet" body="Confirmed admissions will appear with their server-generated admission number." icon={<UserRoundPlus size={22} />} /> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Admission</th><th>Patient</th><th>Reason</th><th>Bed</th><th>Admitted</th><th>Status / action</th></tr></thead><tbody>{admissions.map((admission) => <tr key={admission.id}><td><code className="uhid">{admission.admission_number}</code></td><td>{patients.find((p) => p.id === admission.patient_id)?.full_name || 'Patient record'}</td><td>{admission.admission_reason || '—'}</td><td>{admission.bed_id ? beds.find((bed) => bed.id === admission.bed_id)?.bed_number || 'Allocated' : 'Released'}</td><td>{new Date(admission.admitted_at).toLocaleString()}</td><td><span className={`status-pill status-${admission.status}`}>{admission.status.replace(/_/g, ' ')}</span>{admission.status === 'active' && availableBeds.length > 0 && <div className="transfer-row"><select aria-label={`Target bed for ${admission.admission_number}`} value={transferTargets[admission.id] || ''} onChange={(event) => setTransferTargets((current) => ({ ...current, [admission.id]: event.target.value }))}><option value="">Transfer to bed</option>{availableBeds.map((bed) => <option key={bed.id} value={bed.id}>{wardName(bed.ward_id)} · {bed.bed_number}</option>)}</select><button className="text-button block-action" onClick={() => void transfer(admission.id)}>Transfer</button></div>}{admin && admission.bed_id && <button className="text-button block-action" onClick={() => void sendToCleaning(admission.id)}>Send bed to cleaning</button>}</td></tr>)}</tbody></table></div>}</section>
    {admissions.some((admission) => admission.status === 'active' || admission.status === 'discharge_planning') && <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">DISCHARGE FLOW</div><h2>Clinical and billing clearance</h2></div></div><div className="stack-list">{admissions.filter((admission) => admission.status === 'active' || admission.status === 'discharge_planning').map((admission) => <article className="queue-card" key={admission.id}><div className="section-heading"><div><strong>{admission.admission_number} · {patients.find((patient) => patient.id === admission.patient_id)?.full_name || 'Patient record'}</strong><small className="table-subtitle">Complete clinician approval first, then finance confirms the server-checked balance.</small></div><span className={`status-pill status-${admission.status}`}>{admission.status.replace(/_/g, ' ')}</span></div>{admission.status === 'active' && canApproveDischarge && <button className="button button-secondary" onClick={() => void requestDischarge(admission.id)}>Clinician: approve discharge planning</button>}{admission.status === 'discharge_planning' && canFinalizeDischarge && <button className="button button-primary" onClick={() => void finalizeDischarge(admission.id)}>Finance: confirm clearance & discharge</button>}</article>)}</div></section>}
  </div>;
}


