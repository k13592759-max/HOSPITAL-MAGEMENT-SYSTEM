import { useEffect, useMemo, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { ArrowUpRight, BedDouble, CalendarDays, Clock3, Users, UserRoundCheck, Siren, RefreshCw, Stethoscope } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../lib/api';
import type { Summary } from '../types';
import { ErrorNotice, LoadingState, PageHeading } from '../components/Primitives';
import { useAuth } from '../state/AuthContext';

type Trend = { date: string; opd: number };
type DayChoice = 'today' | 'yesterday';
const dateString = (offset: number) => { const d = new Date(); d.setDate(d.getDate() + offset); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

export function DashboardPage() {
  const { user } = useAuth();
  const location = useLocation();
  const isClinic = user?.organization_type === 'clinic';
  const [summary, setSummary] = useState<Summary | null>(null);
  const [trends, setTrends] = useState<Trend[]>([]);
  const [dayChoice, setDayChoice] = useState<DayChoice>('today');
  const [trendDays, setTrendDays] = useState(7);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const selectedDay = dayChoice === 'today' ? dateString(0) : dateString(-1);

  async function load() {
    setError(''); setLoading(true);
    try {
      const [summaryResponse, trendResponse] = await Promise.all([
        api.get<Summary>(`/dashboard/summary?day=${selectedDay}`),
        api.get<Trend[]>(`/dashboard/trends?days=${trendDays}`),
      ]);
      setSummary(summaryResponse.data); setTrends(trendResponse.data); setUpdatedAt(new Date());
    } catch { setError('The dashboard could not reach the hospital server. Check that the backend is running.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [selectedDay, trendDays]);
  const cards = useMemo(() => {
    if (!summary) return [];
    if (isClinic) return [
      { label: 'Registered patients', value: summary.total_patients, hint: 'Clinic patient records', icon: Users, tint: 'blue' },
      { label: dayChoice === 'today' ? "Today's clinic visits" : "Yesterday's clinic visits", value: summary.opd_today, hint: 'Appointments and walk-ins', icon: CalendarDays, tint: 'teal' },
      { label: 'Waiting patients', value: summary.pending_opd, hint: 'Scheduled or waiting', icon: Clock3, tint: 'amber' },
      { label: 'Completed consultations', value: summary.completed_opd, hint: 'Selected date', icon: UserRoundCheck, tint: 'violet' },
      { label: 'Active doctors', value: summary.active_doctors, hint: 'Enabled doctor accounts', icon: Stethoscope, tint: 'green' },
    ];
    return [
      { label: 'Registered patients', value: summary.total_patients, hint: 'All hospital records', icon: Users, tint: 'blue' },
      { label: dayChoice === 'today' ? "Today's OPD visits" : "Yesterday's OPD visits", value: summary.opd_today, hint: 'Appointments and walk-ins', icon: CalendarDays, tint: 'teal' },
      { label: 'Current IPD admissions', value: summary.ipd_current, hint: 'Active and discharge planning', icon: UserRoundCheck, tint: 'violet' },
      { label: 'Available beds', value: summary.available_beds, hint: `${summary.occupied_beds} occupied`, icon: BedDouble, tint: 'green' },
      { label: 'Waiting OPD queue', value: summary.pending_opd, hint: 'Scheduled or waiting', icon: Clock3, tint: 'amber' },
      { label: 'Active emergency cases', value: summary.emergency_active, hint: 'Needs staff review', icon: Siren, tint: 'rose' },
    ];
  }, [summary, dayChoice, isClinic]);

  return <div className="page-content">
    {location.state?.registrationComplete && <div className="success-notice" role="status">Organization registration is complete. You are signed in to its isolated workspace. This development account is unverified because no email or SMS provider is configured.</div>}
    <PageHeading eyebrow={isClinic ? 'CLINIC OPERATIONS' : 'HOSPITAL OPERATIONS'} title={isClinic ? `${user?.organization_name || 'Clinic'} dashboard` : `Good ${new Date().getHours() < 12 ? 'morning' : 'afternoon'}, ${user?.full_name.split(' ')[0] || 'there'}`} description={isClinic ? 'A live view of patient visits, waiting queue and clinic staff.' : 'A live view of patient flow and bed capacity across your hospital.'} actions={<button onClick={() => void load()} className="button button-secondary"><RefreshCw size={16} /> Refresh</button>} />
    <div className="toolbar-row"><div className="date-tabs" role="group" aria-label="Dashboard date filter"><button className={dayChoice === 'today' ? 'date-tab active' : 'date-tab'} onClick={() => setDayChoice('today')}>Today</button><button className={dayChoice === 'yesterday' ? 'date-tab active' : 'date-tab'} onClick={() => setDayChoice('yesterday')}>Yesterday</button><span className="date-separator" /><select aria-label="Trend date range" value={trendDays} onChange={(event) => setTrendDays(Number(event.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option></select></div><span className="updated-label">{updatedAt ? `Updated ${updatedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : 'Live data'}</span></div>
    {error && <ErrorNotice message={error} />}
    {loading && !summary ? <LoadingState /> : summary && <>
      <section className="metric-grid" aria-label="Hospital metrics">{cards.map(({ label, value, hint, icon: Icon, tint }) => <article className="metric-card" key={label}><div className={`metric-icon metric-${tint}`}><Icon size={19} /></div><div className="metric-value">{value.toLocaleString()}</div><div className="metric-label">{label}</div><div className="metric-hint">{hint}</div></article>)}</section>
      <section className={isClinic ? 'dashboard-grid clinic-dashboard-grid' : 'dashboard-grid'}><article className="panel chart-panel"><div className="panel-heading"><div><div className="eyebrow">PATIENT FLOW</div><h2>{isClinic ? 'Clinic visits' : 'OPD visits'}</h2></div><span className="panel-tag"><span className="legend-dot" /> Registrations</span></div><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={trends} margin={{ top: 10, right: 12, left: -18, bottom: 0 }}><defs><linearGradient id="opdFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#1596a4" stopOpacity={0.2} /><stop offset="95%" stopColor="#1596a4" stopOpacity={0.01} /></linearGradient></defs><CartesianGrid stroke="#edf1f5" vertical={false} /><XAxis dataKey="date" tickFormatter={(value: string) => new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} tickLine={false} axisLine={false} tick={{ fill: '#8b9aad', fontSize: 11 }} dy={8} /><YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#8b9aad', fontSize: 11 }} /><Tooltip labelFormatter={(value) => new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })} contentStyle={{ border: '1px solid #e6edf3', borderRadius: 12, boxShadow: '0 8px 24px #17324f14' }} /><Area type="monotone" dataKey="opd" stroke="#1596a4" strokeWidth={2.5} fill="url(#opdFill)" activeDot={{ r: 5, strokeWidth: 2 }} /></AreaChart></ResponsiveContainer></div></article>{!isClinic && <article className="panel occupancy-panel"><div className="panel-heading"><div><div className="eyebrow">CAPACITY</div><h2>Bed occupancy</h2></div><BedDouble size={19} className="panel-muted-icon" /></div><div className="occupancy-number">{summary.occupied_beds + summary.available_beds > 0 ? Math.round((summary.occupied_beds / (summary.occupied_beds + summary.available_beds)) * 100) : 0}<small>%</small></div><p className="muted-copy">of configured beds currently occupied</p><div className="occupancy-track"><span style={{ width: `${summary.occupied_beds + summary.available_beds > 0 ? Math.round((summary.occupied_beds / (summary.occupied_beds + summary.available_beds)) * 100) : 0}%` }} /></div><div className="occupancy-legend"><span><i className="occupied-swatch" /> Occupied <b>{summary.occupied_beds}</b></span><span><i className="available-swatch" /> Available <b>{summary.available_beds}</b></span></div><div className="privacy-note"><ShieldMark /> Numbers come from this hospital's database.</div></article>}</section>
      <div className="phase-note"><div className="phase-note-icon"><ArrowUpRight size={18} /></div><div><strong>{isClinic ? 'Clinic workflow overview' : 'Operations overview'}</strong><p>{isClinic ? 'Patient registration, clinic visits and queue counts are shown here. Billing totals and follow-up analytics are not included in this dashboard yet.' : 'Revenue, laboratory, pharmacy, surgery and department analytics will appear after those modules are implemented and connected to the hospital database.'}</p></div><span className="phase-status">Phased delivery</span></div>
    </>}
  </div>;
}

function ShieldMark() { return <span className="shield-mark" aria-hidden="true">✓</span>; }

