import type { Role } from './state/AuthContext';

export type Patient = {
  id: string; hospital_id: string; uhid: string; full_name: string; mobile: string;
  date_of_birth: string | null; age_years: number | null; gender: string; address: string; city: string;
  state: string; emergency_contact: string; blood_group: string; allergies: string; medical_history: string;
  demo_record: boolean; created_at: string;
};
export type Department = { id: string; hospital_id: string; name: string; code: string; active: boolean };
export type Staff = { id: string; hospital_id: string; department_id: string | null; full_name: string; email: string; phone: string; role: Role; active: boolean };
export type Appointment = {
  id: string; patient_id: string; department_id: string; doctor_id: string | null; service_date: string;
  token_number: number; visit_type: string; status: 'scheduled' | 'waiting' | 'in_consultation' | 'completed' | 'cancelled';
  reason: string; consultation_note: string; follow_up_date: string | null;
  patient: Patient; department: Department;
};
export type Ward = { id: string; hospital_id: string; name: string; ward_type: string; bed_daily_charge_paise: number };
export type Bed = { id: string; hospital_id: string; ward_id: string; bed_number: string; status: 'available' | 'occupied' | 'reserved' | 'cleaning' | 'maintenance'; bed_daily_charge_paise: number };
export type Admission = { id: string; patient_id: string; department_id: string; bed_id: string | null; admission_number: string; admission_reason: string; provisional_diagnosis: string; status: 'active' | 'discharge_planning' | 'discharged' | 'cancelled'; admitted_at: string };
export type Summary = { total_patients: number; opd_today: number; ipd_current: number; available_beds: number; occupied_beds: number; pending_opd: number; emergency_active: number; completed_opd: number; active_doctors: number };
export type EmergencyCase = { id: string; hospital_id: string; patient_id: string | null; case_number: string; patient_name_reported: string; mobile_reported: string; arrival_at: string; triage_category: 'unassigned' | 'red' | 'orange' | 'yellow' | 'green'; chief_complaint: string; assigned_doctor_id: string | null; assigned_nurse_id: string | null; emergency_notes: string; converted_admission_id: string | null; status: string; disposition: string; closed_at: string | null };
export type Vital = { id: string; hospital_id: string; patient_id: string; admission_id: string | null; recorded_by: string; systolic_mmhg: number | null; diastolic_mmhg: number | null; pulse_bpm: number | null; temperature_c: string | null; respiratory_rate: number | null; oxygen_saturation: number | null; height_cm: string | null; weight_kg: string | null; notes: string; recorded_at: string };
export type NursingTask = { id: string; hospital_id: string; patient_id: string; admission_id: string | null; assigned_to: string | null; created_by: string; title: string; notes: string; due_at: string | null; status: 'pending' | 'completed' | 'cancelled'; completed_by: string | null; completed_at: string | null };
