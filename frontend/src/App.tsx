import { lazy, Suspense } from 'react';
import type { ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { LoadingState } from './components/Primitives';
import { useAuth } from './state/AuthContext';

const LoginPage = lazy(() => import('./pages/LoginPage').then((module) => ({ default: module.LoginPage })));
const RegisterPage = lazy(() => import('./pages/RegisterPage').then((module) => ({ default: module.RegisterPage })));
const DashboardPage = lazy(() => import('./pages/DashboardPage').then((module) => ({ default: module.DashboardPage })));
const PatientsPage = lazy(() => import('./pages/PatientsPage').then((module) => ({ default: module.PatientsPage })));
const OpdPage = lazy(() => import('./pages/OpdPage').then((module) => ({ default: module.OpdPage })));
const IpdPage = lazy(() => import('./pages/IpdPage').then((module) => ({ default: module.IpdPage })));
const SetupPage = lazy(() => import('./pages/SetupPage').then((module) => ({ default: module.SetupPage })));
const EmergencyPage = lazy(() => import('./pages/EmergencyPage').then((module) => ({ default: module.EmergencyPage })));
const NursingPage = lazy(() => import('./pages/NursingPage').then((module) => ({ default: module.NursingPage })));
const OperationsPages = () => import('./pages/OperationsPages');
const PharmacyPage = lazy(() => OperationsPages().then((module) => ({ default: module.PharmacyPage })));
const LaboratoryPage = lazy(() => OperationsPages().then((module) => ({ default: module.LaboratoryPage })));
const BillingPage = lazy(() => OperationsPages().then((module) => ({ default: module.BillingPage })));
const RadiologyOTPage = lazy(() => OperationsPages().then((module) => ({ default: module.RadiologyOTPage })));
const AdministrationPage = lazy(() => OperationsPages().then((module) => ({ default: module.AdministrationPage })));
const ReportsPage = lazy(() => OperationsPages().then((module) => ({ default: module.ReportsPage })));

function ProtectedLayout() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Checking secure session" />;
  if (!user) return <Navigate to="/login" replace />;
  return <AppShell />;
}

function OrganizationFeature({ feature, hospitalOnly = false, children }: { feature?: string; hospitalOnly?: boolean; children: ReactNode }) {
  const { user } = useAuth();
  if (hospitalOnly && user?.organization_type === 'clinic') return <Navigate to="/" replace />;
  if (feature && user?.organization_type === 'clinic' && !user.organization_features[feature]) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return <Suspense fallback={<LoadingState label="Loading hospital workspace" />}><Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route path="/register" element={<RegisterPage />} />
    <Route element={<ProtectedLayout />}>
      <Route index element={<DashboardPage />} />
      <Route path="patients" element={<PatientsPage />} />
      <Route path="opd" element={<OpdPage />} />
      <Route path="ipd" element={<OrganizationFeature feature="ipd"><IpdPage /></OrganizationFeature>} />
      <Route path="emergency" element={<OrganizationFeature feature="emergency"><EmergencyPage /></OrganizationFeature>} />
      <Route path="nursing" element={<NursingPage />} />
      <Route path="pharmacy" element={<OrganizationFeature feature="pharmacy"><PharmacyPage /></OrganizationFeature>} />
      <Route path="laboratory" element={<OrganizationFeature feature="laboratory"><LaboratoryPage /></OrganizationFeature>} />
      <Route path="billing" element={<BillingPage />} />
      <Route path="radiology-ot" element={<OrganizationFeature feature="ot" hospitalOnly><RadiologyOTPage /></OrganizationFeature>} />
      <Route path="administration" element={<OrganizationFeature hospitalOnly><AdministrationPage /></OrganizationFeature>} />
      <Route path="reports" element={<ReportsPage />} />
      <Route path="setup" element={<SetupPage />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></Suspense>;
}

