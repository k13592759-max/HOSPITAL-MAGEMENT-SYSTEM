from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_id() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    SUPER_ADMIN = "super_admin"
    HOSPITAL_ADMIN = "hospital_admin"
    RECEPTIONIST = "receptionist"
    DOCTOR = "doctor"
    NURSE = "nurse"
    PHARMACIST = "pharmacist"
    LAB_TECHNICIAN = "lab_technician"
    RADIOLOGIST = "radiologist"
    BILLING_EXECUTIVE = "billing_executive"
    ACCOUNTANT = "accountant"
    OT_STAFF = "ot_staff"
    HR_MANAGER = "hr_manager"
    STORE_MANAGER = "store_manager"


class AppointmentStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    WAITING = "waiting"
    IN_CONSULTATION = "in_consultation"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class BedStatus(str, enum.Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    RESERVED = "reserved"
    CLEANING = "cleaning"
    MAINTENANCE = "maintenance"


class AdmissionStatus(str, enum.Enum):
    ACTIVE = "active"
    DISCHARGE_PLANNING = "discharge_planning"
    DISCHARGED = "discharged"
    CANCELLED = "cancelled"


class Hospital(Base):
    __tablename__ = "hospitals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    organization_type: Mapped[str] = mapped_column(String(16), nullable=False, default="hospital")
    clinic_type: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    logo_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    owner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    doctor_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    medical_registration_number: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    specialization: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    mobile: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(254), nullable=False, default="")
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="Maharashtra")
    postal_code: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    consultation_timings: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    working_days: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    available_services: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    contact_number: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    features: Mapped[dict[str, bool]] = mapped_column(JSON, nullable=False, default=dict)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    users: Mapped[list[User]] = relationship(back_populates="hospital")


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("hospital_id", "code", name="uq_department_hospital_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("hospital_id", "email", name="uq_user_hospital_email"),
        Index(
            "uq_user_hospital_phone",
            "hospital_id",
            "phone",
            unique=True,
            sqlite_where=text("phone <> ''"),
            postgresql_where=text("phone <> ''"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=32), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    hospital: Mapped[Hospital] = relationship(back_populates="users")
    doctor_profile: Mapped[DoctorProfile | None] = relationship(back_populates="user", uselist=False)

    @property
    def organization_type(self) -> str:
        return self.hospital.organization_type if self.hospital else "hospital"

    @property
    def organization_name(self) -> str:
        return self.hospital.name if self.hospital else ""

    @property
    def organization_features(self) -> dict[str, bool]:
        return self.hospital.features if self.hospital else {}


class DoctorProfile(Base):
    __tablename__ = "doctor_profiles"
    __table_args__ = (UniqueConstraint("hospital_id", "registration_number", name="uq_doctor_registration"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    qualifications: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    registration_number: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    specialization: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    consultation_fee_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    working_hours: Mapped[str] = mapped_column(String(120), default="", nullable=False)

    user: Mapped[User] = relationship(back_populates="doctor_profile")


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (
        UniqueConstraint("hospital_id", "uhid", name="uq_patient_hospital_uhid"),
        CheckConstraint("age_years IS NULL OR (age_years >= 0 AND age_years <= 125)", name="ck_patient_age"),
        Index("ix_patient_hospital_phone", "hospital_id", "mobile"),
        Index("ix_patient_hospital_name", "hospital_id", "full_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    uhid: Mapped[str] = mapped_column(String(40), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    mobile: Mapped[str] = mapped_column(String(24), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    age_years: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String(32), nullable=False)
    address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(100), default="Maharashtra", nullable=False)
    emergency_contact: Mapped[str] = mapped_column(String(24), default="", nullable=False)
    blood_group: Mapped[str] = mapped_column(String(8), default="", nullable=False)
    allergies: Mapped[str] = mapped_column(Text, default="", nullable=False)
    medical_history: Mapped[str] = mapped_column(Text, default="", nullable=False)
    demo_record: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class DailyTokenSequence(Base):
    __tablename__ = "daily_token_sequences"
    __table_args__ = (UniqueConstraint("hospital_id", "department_id", "service_date", name="uq_daily_token_scope"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        UniqueConstraint("hospital_id", "department_id", "service_date", "token_number", name="uq_opd_daily_token"),
        Index("ix_appointment_queue", "hospital_id", "service_date", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), index=True)
    doctor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_number: Mapped[int] = mapped_column(Integer, nullable=False)
    visit_type: Mapped[str] = mapped_column(String(24), default="walk_in", nullable=False)
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, native_enum=False, length=32), default=AppointmentStatus.WAITING, nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    consultation_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    patient: Mapped[Patient] = relationship()
    department: Mapped[Department] = relationship()
    doctor: Mapped[User | None] = relationship(foreign_keys=[doctor_id])


class Ward(Base):
    __tablename__ = "wards"
    __table_args__ = (UniqueConstraint("hospital_id", "name", name="uq_ward_hospital_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    ward_type: Mapped[str] = mapped_column(String(32), nullable=False)
    bed_daily_charge_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Bed(Base):
    __tablename__ = "beds"
    __table_args__ = (
        UniqueConstraint("hospital_id", "bed_number", name="uq_bed_hospital_number"),
        CheckConstraint("bed_daily_charge_paise >= 0", name="ck_bed_charge_nonnegative"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    ward_id: Mapped[str] = mapped_column(ForeignKey("wards.id", ondelete="CASCADE"), index=True)
    bed_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[BedStatus] = mapped_column(Enum(BedStatus, native_enum=False, length=24), default=BedStatus.AVAILABLE, nullable=False)
    bed_daily_charge_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    ward: Mapped[Ward] = relationship()


class IPDAdmission(Base):
    __tablename__ = "ipd_admissions"
    __table_args__ = (UniqueConstraint("hospital_id", "admission_number", name="uq_admission_hospital_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"))
    bed_id: Mapped[str | None] = mapped_column(ForeignKey("beds.id", ondelete="SET NULL"), index=True)
    admission_number: Mapped[str] = mapped_column(String(40), nullable=False)
    admission_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    provisional_diagnosis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    referring_doctor: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    treating_doctor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[AdmissionStatus] = mapped_column(Enum(AdmissionStatus, native_enum=False, length=32), default=AdmissionStatus.ACTIVE, nullable=False)
    admitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discharge_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    discharge_approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL", name="fk_admission_discharge_approver"))
    discharge_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    patient: Mapped[Patient] = relationship()
    bed: Mapped[Bed | None] = relationship()


class BedAllocation(Base):
    __tablename__ = "bed_allocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    admission_id: Mapped[str] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="CASCADE"), index=True)
    bed_id: Mapped[str] = mapped_column(ForeignKey("beds.id", ondelete="RESTRICT"), index=True)
    allocated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index(
    "uq_active_bed_allocation",
    BedAllocation.bed_id,
    unique=True,
    sqlite_where=BedAllocation.released_at.is_(None),
    postgresql_where=BedAllocation.released_at.is_(None),
)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class EmergencyCase(Base):
    __tablename__ = "emergency_cases"
    __table_args__ = (UniqueConstraint("hospital_id", "case_number", name="uq_emergency_hospital_case"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patients.id", ondelete="SET NULL"), index=True)
    case_number: Mapped[str] = mapped_column(String(40), nullable=False)
    patient_name_reported: Mapped[str] = mapped_column(String(160), default="Unknown patient", nullable=False)
    mobile_reported: Mapped[str] = mapped_column(String(24), default="", nullable=False)
    arrival_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    triage_category: Mapped[str] = mapped_column(String(24), default="unassigned", nullable=False)
    chief_complaint: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assigned_doctor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    assigned_nurse_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL", name="fk_emergency_assigned_nurse"))
    emergency_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    converted_admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL", name="fk_emergency_converted_admission"))
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    disposition: Mapped[str] = mapped_column(String(24), default="", nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VitalRecord(Base):
    __tablename__ = "vital_records"
    __table_args__ = (
        CheckConstraint("systolic_mmhg IS NULL OR systolic_mmhg BETWEEN 30 AND 300", name="ck_vital_systolic"),
        CheckConstraint("diastolic_mmhg IS NULL OR diastolic_mmhg BETWEEN 20 AND 200", name="ck_vital_diastolic"),
        CheckConstraint("pulse_bpm IS NULL OR pulse_bpm BETWEEN 1 AND 300", name="ck_vital_pulse"),
        CheckConstraint("temperature_c IS NULL OR temperature_c BETWEEN 25 AND 45", name="ck_vital_temperature"),
        CheckConstraint("respiratory_rate IS NULL OR respiratory_rate BETWEEN 1 AND 100", name="ck_vital_respiration"),
        CheckConstraint("oxygen_saturation IS NULL OR oxygen_saturation BETWEEN 1 AND 100", name="ck_vital_oxygen"),
        CheckConstraint("height_cm IS NULL OR height_cm BETWEEN 20 AND 250", name="ck_vital_height"),
        CheckConstraint("weight_kg IS NULL OR weight_kg BETWEEN 0.1 AND 500", name="ck_vital_weight"),
        Index("ix_vitals_patient_time", "hospital_id", "patient_id", "recorded_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    systolic_mmhg: Mapped[int | None] = mapped_column(Integer)
    diastolic_mmhg: Mapped[int | None] = mapped_column(Integer)
    pulse_bpm: Mapped[int | None] = mapped_column(Integer)
    temperature_c: Mapped[float | None] = mapped_column(Numeric(5, 2))
    respiratory_rate: Mapped[int | None] = mapped_column(Integer)
    oxygen_saturation: Mapped[int | None] = mapped_column(Integer)
    height_cm: Mapped[float | None] = mapped_column(Numeric(5, 2))
    weight_kg: Mapped[float | None] = mapped_column(Numeric(6, 2))
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class NursingNote(Base):
    __tablename__ = "nursing_notes"
    __table_args__ = (Index("ix_nursing_note_patient_time", "hospital_id", "patient_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    shift: Mapped[str] = mapped_column(String(24), default="day", nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class NursingTask(Base):
    __tablename__ = "nursing_tasks"
    __table_args__ = (Index("ix_nursing_task_queue", "hospital_id", "status", "due_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    completed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MedicationAdministration(Base):
    __tablename__ = "medication_administrations"
    __table_args__ = (CheckConstraint("status IN ('administered', 'withheld')", name="ck_med_admin_status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    medication_label: Mapped[str] = mapped_column(String(200), nullable=False)
    dose_text: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confirmed_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class Medicine(Base):
    __tablename__ = "medicines"
    __table_args__ = (
        UniqueConstraint("hospital_id", "name", "strength", name="uq_medicine_hospital_name_strength"),
        CheckConstraint("unit_price_paise >= 0 AND reorder_level >= 0", name="ck_medicine_prices_stock"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    generic_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    strength: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    dosage_form: Mapped[str] = mapped_column(String(60), default="tablet", nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MedicineBatch(Base):
    __tablename__ = "medicine_batches"
    __table_args__ = (
        UniqueConstraint("hospital_id", "medicine_id", "batch_number", name="uq_medicine_batch_number"),
        CheckConstraint("quantity_on_hand >= 0 AND quantity_received >= quantity_on_hand", name="ck_batch_quantity"),
        CheckConstraint("sale_price_paise >= 0 AND purchase_price_paise >= 0", name="ck_batch_prices"),
        Index("ix_medicine_batch_fefo", "hospital_id", "medicine_id", "expiry_date", "quantity_on_hand"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    medicine_id: Mapped[str] = mapped_column(ForeignKey("medicines.id", ondelete="RESTRICT"), index=True)
    batch_number: Mapped[str] = mapped_column(String(80), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_received: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, nullable=False)
    purchase_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    sale_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("medicine_batches.id", ondelete="RESTRICT"), index=True)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36))
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    appointment_id: Mapped[str | None] = mapped_column(ForeignKey("appointments.id", ondelete="SET NULL"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(24), default="approved", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    dispensed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PrescriptionLine(Base):
    __tablename__ = "prescription_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    prescription_id: Mapped[str] = mapped_column(ForeignKey("prescriptions.id", ondelete="CASCADE"), index=True)
    medicine_id: Mapped[str] = mapped_column(ForeignKey("medicines.id", ondelete="RESTRICT"), index=True)
    dose: Mapped[str] = mapped_column(String(100), nullable=False)
    route: Mapped[str] = mapped_column(String(50), default="oral", nullable=False)
    frequency: Mapped[str] = mapped_column(String(100), nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)


class LabTest(Base):
    __tablename__ = "lab_tests"
    __table_args__ = (UniqueConstraint("hospital_id", "code", name="uq_lab_test_hospital_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    specimen: Mapped[str] = mapped_column(String(80), default="blood", nullable=False)
    price_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LabOrder(Base):
    __tablename__ = "lab_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    ordered_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(24), default="ordered", nullable=False)
    clinical_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class LabOrderLine(Base):
    __tablename__ = "lab_order_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    order_id: Mapped[str] = mapped_column(ForeignKey("lab_orders.id", ondelete="CASCADE"), index=True)
    test_id: Mapped[str] = mapped_column(ForeignKey("lab_tests.id", ondelete="RESTRICT"), index=True)
    result_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    entered_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    entered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("hospital_id", "invoice_number", name="uq_invoice_hospital_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    invoice_number: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String(24), nullable=False)
    reference: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    received_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class RadiologyOrder(Base):
    __tablename__ = "radiology_orders"
    __table_args__ = (Index("ix_radiology_queue", "hospital_id", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    modality: Mapped[str] = mapped_column(String(40), nullable=False)
    procedure_name: Mapped[str] = mapped_column(String(160), nullable=False)
    clinical_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ordered", nullable=False)
    report_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    reported_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    performed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OTBooking(Base):
    __tablename__ = "ot_bookings"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_ot_booking_time_order"),
        Index("ix_ot_booking_schedule", "hospital_id", "starts_at", "ends_at", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), index=True)
    admission_id: Mapped[str | None] = mapped_column(ForeignKey("ipd_admissions.id", ondelete="SET NULL"), index=True)
    procedure_name: Mapped[str] = mapped_column(String(160), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    anesthesia_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"
    __table_args__ = (
        UniqueConstraint("hospital_id", "claim_number", name="uq_insurance_claim_number"),
        CheckConstraint("claimed_paise > 0 AND approved_paise >= 0", name="ck_insurance_claim_amounts"),
        Index("ix_insurance_claim_queue", "hospital_id", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), index=True)
    claim_number: Mapped[str] = mapped_column(String(48), nullable=False)
    payer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    policy_reference: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    claimed_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    submitted_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (UniqueConstraint("hospital_id", "order_number", name="uq_purchase_order_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    order_number: Mapped[str] = mapped_column(String(48), nullable=False)
    vendor_name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (CheckConstraint("quantity_ordered > 0 AND quantity_received >= 0 AND quantity_received <= quantity_ordered AND unit_price_paise >= 0", name="ck_purchase_order_line_quantities"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    order_id: Mapped[str] = mapped_column(ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True)
    medicine_id: Mapped[str] = mapped_column(ForeignKey("medicines.id", ondelete="RESTRICT"), index=True)
    quantity_ordered: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_received: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)


class StaffAttendance(Base):
    __tablename__ = "staff_attendance"
    __table_args__ = (
        UniqueConstraint("hospital_id", "staff_id", "shift_date", "shift_code", name="uq_staff_attendance_shift"),
        CheckConstraint("status IN ('present', 'absent', 'leave')", name="ck_staff_attendance_status"),
        Index("ix_staff_attendance_date", "hospital_id", "shift_date", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    staff_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    shift_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift_code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    check_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

