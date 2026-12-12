import { useEffect, useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Building2, Plus, RefreshCw, ShieldCheck, Users } from 'lucide-react';
import { api } from '../lib/api';
import type { Department, Staff } from '../types';
import { useAuth, type Role } from '../state/AuthContext';
import { EmptyState, ErrorNotice, FieldError, LoadingState, PageHeading } from '../components/Primitives';

const departmentSchema = z.object({ name: z.string().trim().min(2, 'Name is required.').max(100), code: z.string().trim().min(2).max(24).regex(/^[A-Za-z0-9_-]+$/, 'Use letters, numbers, hyphens or underscores.') });
const staffSchema = z.object({ full_name: z.string().trim().min(2).max(160), email: z.string().email('Enter a valid email address.'), phone: z.string().max(30), password: z.string().min(12, 'Use at least 12 characters.').max(128), role: z.enum(['hospital_admin','receptionist','doctor','nurse','pharmacist','lab_technician','radiologist','billing_executive','accountant','ot_staff','hr_manager','store_manager']), department_id: z.string().optional(), qualifications: z.string().max(160), registration_number: z.string().max(80), specialization: z.string().max(100), consultation_fee_rupees: z.coerce.number().min(0).max(100000), working_hours: z.string().max(120) });
type DepartmentInput = z.input<typeof departmentSchema>;
type DepartmentForm = z.output<typeof departmentSchema>;
type StaffInput = z.input<typeof staffSchema>;
type StaffForm = z.output<typeof staffSchema>;
const staffRoles: { value: Role; label: string }[] = [
  { value: 'hospital_admin', label: 'Hospital administrator' }, { value: 'receptionist', label: 'Receptionist' }, { value: 'doctor', label: 'Doctor' }, { value: 'nurse', label: 'Nurse' }, { value: 'pharmacist', label: 'Pharmacist' }, { value: 'lab_technician', label: 'Laboratory technician' }, { value: 'radiologist', label: 'Radiologist' }, { value: 'billing_executive', label: 'Billing executive' }, { value: 'accountant', label: 'Accountant' }, { value: 'ot_staff', label: 'OT staff' }, { value: 'hr_manager', label: 'HR manager' }, { value: 'store_manager', label: 'Store manager' },
];
const staffDefault: StaffInput = { full_name: '', email: '', phone: '', password: '', role: 'receptionist', department_id: '', qualifications: '', registration_number: '', specialization: '', consultation_fee_rupees: 0, working_hours: '' };

export function SetupPage() {
  const { user } = useAuth();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const isAdmin = user?.role === 'hospital_admin' || user?.role === 'super_admin';
  const departmentForm = useForm<DepartmentInput, unknown, DepartmentForm>({ resolver: zodResolver(departmentSchema), defaultValues: { name: '', code: '' } });
  const staffForm = useForm<StaffInput, unknown, StaffForm>({ resolver: zodResolver(staffSchema), defaultValues: staffDefault });
  const staffRole = staffForm.watch('role');

  async function load() {
    setLoading(true); setError('');
    try { const [departmentsResult, staffResult] = await Promise.all([api.get<Department[]>('/setup/departments'), api.get<Staff[]>('/setup/staff')]); setDepartments(departmentsResult.data); setStaff(staffResult.data); }
    catch { setError('Hospital setup data could not be loaded.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);

  async function createDepartment(values: DepartmentForm) {
    setSaving(true); setError('');
    try { await api.post('/setup/departments', values); departmentForm.reset({ name: '', code: '' }); await load(); }
    catch { setError('Could not save department. Check that its code is not already in use.'); }
    finally { setSaving(false); }
  }
  async function createStaff(values: StaffForm) {
    setSaving(true); setError('');
    const { consultation_fee_rupees, ...rest } = values;
    try { await api.post('/setup/staff', { ...rest, consultation_fee_paise: Math.round(consultation_fee_rupees * 100), department_id: rest.department_id || null }); staffForm.reset(staffDefault); await load(); }
    catch { setError('Could not create staff account. Email and doctor registration numbers must be unique within this hospital.'); }
    finally { setSaving(false); }
  }

  if (!isAdmin) return <div className="page-content"><PageHeading eyebrow="HOSPITAL SETUP" title="Access restricted" description="Only hospital administrators can manage staff accounts and departments." /><div className="panel access-panel"><ShieldCheck size={24} /><strong>Administrator permission required</strong><p>Ask your hospital administrator to configure this workspace.</p></div></div>;
  return <div className="page-content">
    <PageHeading eyebrow="HOSPITAL ADMINISTRATION" title="Hospital setup" description="Configure departments and create individual staff accounts with role-based permissions." actions={<button className="button button-secondary" onClick={() => void load()}><RefreshCw size={16} /> Refresh</button>} />
    {error && <ErrorNotice message={error} />}
    <div className="setup-grid"><section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">ORGANIZATION</div><h2>Departments</h2><p>Each department has a unique short code used in operational lists.</p></div><Building2 size={20} className="panel-muted-icon" /></div><form className="compact-form" onSubmit={departmentForm.handleSubmit(createDepartment)}><label>Department name<input {...departmentForm.register('name')} placeholder="e.g. General Medicine" /></label><FieldError message={departmentForm.formState.errors.name?.message} /><label>Department code<input {...departmentForm.register('code')} placeholder="e.g. GEN" /></label><FieldError message={departmentForm.formState.errors.code?.message} /><button className="button button-primary" disabled={saving}><Plus size={16} /> Add department</button></form><div className="setup-list">{loading ? <LoadingState label="Loading departments" /> : departments.length ? departments.map((department) => <div className="setup-list-row" key={department.id}><span className="setup-list-icon"><Building2 size={16} /></span><strong>{department.name}</strong><code>{department.code}</code></div>) : <EmptyState title="No departments" body="Add the departments your hospital currently operates." />}</div></section>
      <section className="panel section-panel"><div className="section-heading"><div><div className="eyebrow">PEOPLE & ACCESS</div><h2>Staff accounts</h2><p>Passwords are stored as Argon2 hashes and never returned to the browser.</p></div><Users size={20} className="panel-muted-icon" /></div><form className="compact-form staff-create-form" onSubmit={staffForm.handleSubmit(createStaff)}><label>Full name<input {...staffForm.register('full_name')} placeholder="Staff member name" /></label><FieldError message={staffForm.formState.errors.full_name?.message} /><label>Email<input type="email" autoComplete="off" {...staffForm.register('email')} placeholder="name@hospital.com" /></label><FieldError message={staffForm.formState.errors.email?.message} /><label>Phone<input type="tel" {...staffForm.register('phone')} placeholder="Contact number" /></label><label>Role<select {...staffForm.register('role')}>{staffRoles.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label><label>Department<select {...staffForm.register('department_id')}><option value="">No department</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></label>{staffRole === 'doctor' && <><label>Qualifications<input {...staffForm.register('qualifications')} placeholder="e.g. MBBS, MD" /></label><label>Registration number<input {...staffForm.register('registration_number')} placeholder="Medical council registration" /></label><label>Specialization<input {...staffForm.register('specialization')} placeholder="Specialty" /></label><label>Consultation fee (₹)<input type="number" min="0" {...staffForm.register('consultation_fee_rupees')} /></label><label>Working hours<input {...staffForm.register('working_hours')} placeholder="e.g. Mon–Fri, 09:00–13:00" /></label></>}<label>Temporary password<input type="password" autoComplete="new-password" {...staffForm.register('password')} placeholder="At least 12 characters" /><FieldError message={staffForm.formState.errors.password?.message} /></label><div className="inline-hint">Share the temporary password securely and ask staff to change it. Password reset and invitations are not implemented yet.</div><button className="button button-primary" disabled={saving}>{saving ? 'Creating…' : 'Create staff account'}</button></form><div className="setup-list staff-list">{loading ? <LoadingState label="Loading staff" /> : staff.length ? staff.map((person) => <div className="setup-list-row" key={person.id}><span className="staff-mini-avatar">{person.full_name.split(' ').slice(0,2).map((p) => p[0]).join('').toUpperCase()}</span><span className="staff-row-name"><strong>{person.full_name}</strong><small>{person.email}</small></span><span className="staff-role-pill">{person.role.replace(/_/g, ' ')}</span></div>) : <EmptyState title="No staff accounts" body="Create an account for each team member who needs access." />}</div></section></div>
    <div className="security-strip"><ShieldCheck size={17} /><span>Access is enforced by the API on every request. Hiding a screen in the browser is not the security boundary.</span></div>
  </div>;
}


