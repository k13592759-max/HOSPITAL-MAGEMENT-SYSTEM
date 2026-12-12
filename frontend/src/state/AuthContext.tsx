import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { api } from '../lib/api';

export type Role = 'super_admin' | 'hospital_admin' | 'receptionist' | 'doctor' | 'nurse' | 'pharmacist' | 'lab_technician' | 'radiologist' | 'billing_executive' | 'accountant' | 'ot_staff' | 'hr_manager' | 'store_manager';
export type User = { id: string; hospital_id: string; full_name: string; email: string; phone: string; role: Role; department_id: string | null; verified: boolean; organization_type: 'hospital' | 'clinic'; organization_name: string; organization_features: Record<string, boolean> };
export type RegistrationInput = {
  organization_type: 'hospital' | 'clinic'; organization_name: string; organization_code: string; clinic_type: string; logo_url: string;
  owner_name: string; doctor_name: string; medical_registration_number: string; specialization: string; clinic_mobile: string;
  contact_number: string; address: string; city: string; state: string; postal_code: string; consultation_timings: string;
  working_days: string[]; available_services: string[]; enable_pharmacy: boolean; enable_laboratory: boolean;
  full_name: string; email: string; phone: string; password: string; terms_accepted: boolean;
};
type AuthContextValue = { user: User | null; loading: boolean; signIn: (identifier: string, password: string, organizationCode?: string) => Promise<void>; register: (input: RegistrationInput) => Promise<void>; signOut: () => void };
const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const signOut = useCallback(() => {
    sessionStorage.removeItem('smartcare_access_token');
    setUser(null);
  }, []);

  useEffect(() => {
    const onUnauthorized = () => setUser(null);
    window.addEventListener('smartcare:unauthorized', onUnauthorized);
    const token = sessionStorage.getItem('smartcare_access_token');
    if (!token) { setLoading(false); return () => window.removeEventListener('smartcare:unauthorized', onUnauthorized); }
    api.get<User>('/auth/me').then((response) => setUser(response.data)).catch(() => signOut()).finally(() => setLoading(false));
    return () => window.removeEventListener('smartcare:unauthorized', onUnauthorized);
  }, [signOut]);

  const signIn = useCallback(async (identifier: string, password: string, organizationCode?: string) => {
    const response = await api.post<{ access_token: string; user: User }>('/auth/login', { identifier, password, organization_code: organizationCode || undefined });
    sessionStorage.setItem('smartcare_access_token', response.data.access_token);
    setUser(response.data.user);
  }, []);

  const register = useCallback(async (input: RegistrationInput) => {
    const response = await api.post<{ access_token: string; user: User }>('/auth/register', input);
    sessionStorage.setItem('smartcare_access_token', response.data.access_token);
    setUser(response.data.user);
  }, []);

  const value = useMemo(() => ({ user, loading, signIn, register, signOut }), [user, loading, signIn, register, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}

