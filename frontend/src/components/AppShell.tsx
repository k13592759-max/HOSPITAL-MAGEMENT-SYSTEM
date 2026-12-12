import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { Activity, BarChart3, BedDouble, ChevronDown, ClipboardCheck, ClipboardList, FlaskConical, HeartPulse, LayoutDashboard, LogOut, Menu, Pill, ReceiptText, ScanLine, Settings2, Siren, Stethoscope, Users, X } from 'lucide-react';
import { useAuth } from '../state/AuthContext';

const links = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/patients', label: 'Patients', icon: Users },
  { to: '/opd', label: 'OPD & appointments', icon: ClipboardList },
  { to: '/ipd', label: 'IPD & beds', icon: BedDouble },
  { to: '/emergency', label: 'Emergency', icon: Siren, roles: ['super_admin', 'hospital_admin', 'receptionist', 'doctor', 'nurse'] },
  { to: '/nursing', label: 'Nursing', icon: Stethoscope, roles: ['super_admin', 'hospital_admin', 'doctor', 'nurse'] },
  { to: '/pharmacy', label: 'Pharmacy', icon: Pill, roles: ['super_admin', 'hospital_admin', 'doctor', 'pharmacist', 'store_manager'] },
  { to: '/laboratory', label: 'Laboratory', icon: FlaskConical, roles: ['super_admin', 'hospital_admin', 'doctor', 'lab_technician'] },
  { to: '/billing', label: 'Billing', icon: ReceiptText, roles: ['super_admin', 'hospital_admin', 'billing_executive', 'accountant'] },
  { to: '/radiology-ot', label: 'Radiology & OT', icon: ScanLine, roles: ['super_admin', 'hospital_admin', 'doctor', 'radiologist', 'ot_staff'] },
  { to: '/administration', label: 'Insurance, stock & HR', icon: ClipboardCheck, roles: ['super_admin', 'hospital_admin', 'billing_executive', 'accountant', 'store_manager', 'pharmacist', 'hr_manager'] },
  { to: '/reports', label: 'Reports & export', icon: BarChart3 },
  { to: '/setup', label: 'Organization setup', icon: Settings2, adminOnly: true },
];

export function AppShell() {
  const { user, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const isClinic = user?.organization_type === 'clinic';
  const features = user?.organization_features || {};
  const hiddenClinicRoutes = new Set(['/ipd', '/emergency', '/radiology-ot', '/administration']);
  const navLinks = links.filter((link) => {
    if (link.adminOnly && user?.role !== 'super_admin' && user?.role !== 'hospital_admin') return false;
    if (link.roles && !link.roles.includes(user?.role || '')) return false;
    if (isClinic && hiddenClinicRoutes.has(link.to)) return false;
    if (isClinic && link.to === '/pharmacy' && !features.pharmacy) return false;
    if (isClinic && link.to === '/laboratory' && !features.laboratory) return false;
    return true;
  });
  const initials = user?.full_name.split(' ').map((part) => part[0]).slice(0, 2).join('').toUpperCase() || 'SC';

  return <div className="app-frame">
    {open && <button aria-label="Close navigation overlay" className="mobile-scrim" onClick={() => setOpen(false)} />}
    <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
      <div className="brand-row"><span className="brand-mark"><HeartPulse size={21} /></span><span><strong>SmartCare</strong><small>HOSPITAL SYSTEM</small></span><button className="icon-button mobile-close" aria-label="Close menu" onClick={() => setOpen(false)}><X size={18} /></button></div>
      <div className="hospital-chip"><span className="status-dot" /> <span className="hospital-chip-name">{user?.organization_name || 'Hospital workspace'}</span><ChevronDown size={15} /></div>
      <nav aria-label="Main navigation" className="main-nav">
        <p className="nav-caption">WORKSPACE</p>
        {navLinks.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)} className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}><Icon size={18} /><span>{label}</span></NavLink>)}
        <p className="nav-caption nav-caption-spaced">OPERATIONS</p>
        <div className="coming-soon-list"><span><Activity size={17} /> Clinical record notice</span><small>Use synthetic records during development. Review workflows before live clinical use.</small></div>
      </nav>
      <div className="sidebar-bottom"><div className="support-card"><div className="support-icon"><HeartPulse size={17} /></div><strong>Need a hand?</strong><span>Review the setup guide to prepare your workspace.</span></div><button className="profile-button" onClick={signOut}><span className="avatar">{initials}</span><span className="profile-label"><strong>{user?.full_name}</strong><small>{user?.role.replace(/_/g, ' ')}</small></span><LogOut size={17} className="logout-icon" /><span className="sr-only">Sign out</span></button></div>
    </aside>
    <main className="main-column">
      <header className="topbar"><button className="icon-button mobile-menu" aria-label="Open navigation menu" onClick={() => setOpen(true)}><Menu size={20} /></button><div className="breadcrumb"><span>SmartCare</span><span className="crumb-slash">/</span><span className="crumb-current">{user?.organization_name || 'Workspace'}</span></div><div className="topbar-right"><span className="secure-label"><span className="secure-dot" /> Local workspace</span><div className="top-avatar" aria-hidden="true">{initials}</div></div></header>
      <div className="page-wrap">{user && !user.verified && <div className="development-verification-banner" role="status">Development account: email/SMS ownership is unverified. Sign-in works in this development environment; production sign-in requires a verification provider.</div>}<Outlet /></div>
      <footer className="app-footer"><span>SmartCare {isClinic ? 'Clinic' : 'Hospital'} workspace · Local server</span><span>Development build · Not for live clinical use</span></footer>
    </main>
  </div>;
}


