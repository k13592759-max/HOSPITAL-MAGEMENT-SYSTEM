from datetime import date, datetime
from decimal import Decimal
import re
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, TypeAdapter, field_validator, model_validator

from app.models import AdmissionStatus, AppointmentStatus, BedStatus, Role


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    identifier: str = Field(validation_alias=AliasChoices("identifier", "email", "mobile"), min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    organization_code: str | None = Field(default=None, max_length=32)

    @field_validator("identifier", mode="before")
    @classmethod
    def normalize_identifier(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "@" in value:
            return str(TypeAdapter(EmailStr).validate_python(value)).lower()
        digits = re.sub(r"\D", "", value)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if len(digits) != 10 or digits[0] not in "6789":
            raise ValueError("Enter a valid email address or 10-digit Indian mobile number.")
        return digits

    @field_validator("organization_code")
    @classmethod
    def normalize_organization_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else value


class FirstAdminRegistration(BaseModel):
    organization_type: Literal["hospital", "clinic"] = "hospital"
    organization_name: str = Field(validation_alias=AliasChoices("organization_name", "hospital_name"), min_length=2, max_length=160)
    organization_code: str = Field(validation_alias=AliasChoices("organization_code", "hospital_code"), min_length=2, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    clinic_type: str = Field(default="", max_length=80)
    logo_url: str = Field(default="", max_length=500)
    owner_name: str = Field(default="", max_length=160)
    doctor_name: str = Field(default="", max_length=160)
    medical_registration_number: str = Field(default="", max_length=80)
    specialization: str = Field(default="", max_length=100)
    clinic_mobile: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=1000)
    city: str = Field(default="", max_length=100)
    state: str = Field(default="Maharashtra", max_length=100)
    postal_code: str = Field(default="", max_length=12)
    consultation_timings: str = Field(default="", max_length=200)
    working_days: list[str] = Field(default_factory=list, max_length=7)
    available_services: list[str] = Field(default_factory=list, max_length=30)
    contact_number: str = Field(default="", max_length=30)
    enable_pharmacy: bool = False
    enable_laboratory: bool = False
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str = Field(default="", max_length=30)
    password: str = Field(min_length=12, max_length=128)
    terms_accepted: bool = False

    @field_validator("organization_name", "clinic_type", "logo_url", "owner_name", "doctor_name", "medical_registration_number", "specialization", "address", "city", "state", "postal_code", "consultation_timings", "contact_number", "full_name", "phone")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("organization_code")
    @classmethod
    def normalize_organization_code(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("clinic_mobile")
    @classmethod
    def normalize_clinic_mobile(cls, value: str) -> str:
        if not value:
            return value
        digits = re.sub(r"\D", "", value)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if len(digits) != 10 or digits[0] not in "6789":
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return digits

    @field_validator("phone")
    @classmethod
    def normalize_admin_mobile(cls, value: str) -> str:
        if not value:
            return value
        digits = re.sub(r"\D", "", value)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if len(digits) != 10 or digits[0] not in "6789":
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return digits

    @field_validator("working_days")
    @classmethod
    def validate_working_days(cls, value: list[str]) -> list[str]:
        allowed = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
        if any(day not in allowed for day in value) or len(value) != len(set(value)):
            raise ValueError("Choose valid, non-duplicate working days.")
        return value

    @model_validator(mode="after")
    def validate_registration_consent_and_clinic(self) -> "FirstAdminRegistration":
        if not self.terms_accepted:
            raise ValueError("You must accept the development terms and privacy notice.")
        if self.organization_type == "clinic":
            required = {
                "clinic type": self.clinic_type,
                "owner name": self.owner_name,
                "doctor name": self.doctor_name,
                "medical registration number": self.medical_registration_number,
                "specialization": self.specialization,
                "clinic mobile": self.clinic_mobile,
                "address": self.address,
                "city": self.city,
                "state": self.state,
                "PIN code": self.postal_code,
                "consultation timings": self.consultation_timings,
                "working days": self.working_days,
                "available services": self.available_services,
                "clinic contact number": self.contact_number,
            }
            missing = [field for field, value in required.items() if not value]
            if missing:
                raise ValueError(f"Clinic registration requires: {', '.join(missing)}.")
            if not re.fullmatch(r"[1-9][0-9]{5}", self.postal_code):
                raise ValueError("Enter a valid 6-digit Indian PIN code.")
            if self.phone:
                administrator_mobile = re.sub(r"\D", "", self.phone)
                if administrator_mobile.startswith("91") and len(administrator_mobile) == 12:
                    administrator_mobile = administrator_mobile[2:]
                if administrator_mobile != self.clinic_mobile:
                    raise ValueError("For a clinic, administrator mobile must match the clinic mobile number.")
                self.phone = administrator_mobile
        return self


class UserPublic(ORMModel):
    id: str
    hospital_id: str
    department_id: str | None
    full_name: str
    email: EmailStr
    phone: str
    role: Role
    active: bool
    verified: bool
    organization_type: Literal["hospital", "clinic"]
    organization_name: str
    organization_features: dict[str, bool]


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


class HospitalPublic(ORMModel):
    id: str
    name: str
    code: str
    organization_type: Literal["hospital", "clinic"]
    clinic_type: str
    logo_url: str
    owner_name: str
    doctor_name: str
    medical_registration_number: str
    specialization: str
    mobile: str
    email: str
    address: str
    city: str
    state: str
    postal_code: str
    consultation_timings: str
    working_days: list[str]
    available_services: list[str]
    contact_number: str
    features: dict[str, bool]
    timezone: str
    demo: bool


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=24, pattern=r"^[A-Za-z0-9_-]+$")


class DepartmentPublic(ORMModel):
    id: str
    hospital_id: str
    name: str
    code: str
    active: bool


class StaffCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str = Field(default="", max_length=30)
    password: str = Field(min_length=12, max_length=128)
    role: Role
    department_id: str | None = None
    qualifications: str = Field(default="", max_length=160)
    registration_number: str = Field(default="", max_length=80)
    specialization: str = Field(default="", max_length=100)
    consultation_fee_paise: int = Field(default=0, ge=0, le=10_000_000)
    working_hours: str = Field(default="", max_length=120)

    @field_validator("phone")
    @classmethod
    def normalize_staff_mobile(cls, value: str) -> str:
        if not value.strip():
            return ""
        digits = re.sub(r"\D", "", value)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if len(digits) != 10 or digits[0] not in "6789":
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return digits


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    mobile: str = Field(min_length=7, max_length=24)
    date_of_birth: date | None = None
    age_years: int | None = Field(default=None, ge=0, le=125)
    gender: str = Field(min_length=1, max_length=32)
    address: str = Field(default="", max_length=1000)
    city: str = Field(default="", max_length=100)
    state: str = Field(default="Maharashtra", max_length=100)
    emergency_contact: str = Field(default="", max_length=24)
    blood_group: str = Field(default="", max_length=8)
    allergies: str = Field(default="", max_length=2000)
    medical_history: str = Field(default="", max_length=4000)
    allow_duplicate_phone: bool = False

    @field_validator("mobile", "emergency_contact")
    @classmethod
    def normalize_mobile(cls, value: str) -> str:
        return "".join(character for character in value.strip() if character.isdigit() or character == "+")


class PatientPublic(ORMModel):
    id: str
    hospital_id: str
    uhid: str
    full_name: str
    mobile: str
    date_of_birth: date | None
    age_years: int | None
    gender: str
    address: str
    city: str
    state: str
    emergency_contact: str
    blood_group: str
    allergies: str
    medical_history: str
    demo_record: bool
    created_at: datetime


class AppointmentCreate(BaseModel):
    patient_id: str
    department_id: str
    doctor_id: str | None = None
    service_date: date
    scheduled_at: datetime | None = None
    visit_type: str = Field(default="walk_in", pattern=r"^(walk_in|appointment)$")
    reason: str = Field(default="", max_length=2000)


class ConsultationUpdate(BaseModel):
    status: AppointmentStatus | None = None
    consultation_note: str | None = Field(default=None, max_length=8000)
    follow_up_date: date | None = None
    doctor_id: str | None = None


class AppointmentPublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str
    department_id: str
    doctor_id: str | None
    service_date: date
    scheduled_at: datetime | None
    token_number: int
    visit_type: str
    status: AppointmentStatus
    reason: str
    consultation_note: str
    follow_up_date: date | None
    patient: PatientPublic
    department: DepartmentPublic


class WardCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    ward_type: str = Field(min_length=2, max_length=32)
    bed_daily_charge_paise: int = Field(default=0, ge=0, le=100_000_000)


class WardPublic(ORMModel):
    id: str
    hospital_id: str
    name: str
    ward_type: str
    bed_daily_charge_paise: int


class BedCreate(BaseModel):
    ward_id: str
    bed_number: str = Field(min_length=1, max_length=32)
    bed_daily_charge_paise: int = Field(default=0, ge=0, le=100_000_000)


class BedPublic(ORMModel):
    id: str
    hospital_id: str
    ward_id: str
    bed_number: str
    status: BedStatus
    bed_daily_charge_paise: int


class BedStatusUpdate(BaseModel):
    status: BedStatus


class AdmissionCreate(BaseModel):
    patient_id: str
    department_id: str
    bed_id: str
    admission_reason: str = Field(default="", max_length=3000)
    provisional_diagnosis: str = Field(default="", max_length=3000)
    referring_doctor: str = Field(default="", max_length=160)
    treating_doctor_id: str | None = None


class AdmissionPublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str
    department_id: str
    bed_id: str | None
    admission_number: str
    admission_reason: str
    provisional_diagnosis: str
    referring_doctor: str
    treating_doctor_id: str | None
    status: AdmissionStatus
    admitted_at: datetime
    discharged_at: datetime | None


class AdmissionRelease(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AdmissionTransfer(BaseModel):
    new_bed_id: str
    reason: str = Field(min_length=3, max_length=500)


class DashboardSummary(BaseModel):
    total_patients: int
    opd_today: int
    ipd_current: int
    available_beds: int
    occupied_beds: int
    pending_opd: int
    emergency_active: int
    completed_opd: int = 0
    active_doctors: int = 0


class EmergencyCreate(BaseModel):
    patient_id: str | None = None
    patient_name_reported: str = Field(default="Unknown patient", min_length=2, max_length=160)
    mobile_reported: str = Field(default="", max_length=24)
    chief_complaint: str = Field(min_length=2, max_length=3000)

    @field_validator("mobile_reported")
    @classmethod
    def normalize_emergency_mobile(cls, value: str) -> str:
        return "".join(character for character in value.strip() if character.isdigit() or character == "+")


class EmergencyUpdate(BaseModel):
    patient_id: str | None = None
    triage_category: Literal["unassigned", "red", "orange", "yellow", "green"] | None = None
    chief_complaint: str | None = Field(default=None, min_length=2, max_length=3000)
    assigned_doctor_id: str | None = None
    assigned_nurse_id: str | None = None
    emergency_notes: str | None = Field(default=None, max_length=8000)


class EmergencyClose(BaseModel):
    disposition: Literal["discharged", "referred", "admitted"]
    note: str = Field(min_length=3, max_length=2000)


class EmergencyConvert(BaseModel):
    admission_id: str


class EmergencyPublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str | None
    case_number: str
    patient_name_reported: str
    mobile_reported: str
    arrival_at: datetime
    triage_category: str
    chief_complaint: str
    assigned_doctor_id: str | None
    assigned_nurse_id: str | None
    emergency_notes: str
    converted_admission_id: str | None
    status: str
    disposition: str
    closed_at: datetime | None


class VitalCreate(BaseModel):
    patient_id: str
    admission_id: str | None = None
    systolic_mmhg: int | None = Field(default=None, ge=30, le=300)
    diastolic_mmhg: int | None = Field(default=None, ge=20, le=200)
    pulse_bpm: int | None = Field(default=None, ge=1, le=300)
    temperature_c: Decimal | None = Field(default=None, ge=25, le=45, decimal_places=2)
    respiratory_rate: int | None = Field(default=None, ge=1, le=100)
    oxygen_saturation: int | None = Field(default=None, ge=1, le=100)
    height_cm: Decimal | None = Field(default=None, ge=20, le=250, decimal_places=2)
    weight_kg: Decimal | None = Field(default=None, gt=0, le=500, decimal_places=2)
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def require_a_measurement(self) -> "VitalCreate":
        fields = ("systolic_mmhg", "diastolic_mmhg", "pulse_bpm", "temperature_c", "respiratory_rate", "oxygen_saturation", "height_cm", "weight_kg")
        if all(getattr(self, name) is None for name in fields):
            raise ValueError("Record at least one vital sign.")
        if (self.systolic_mmhg is None) != (self.diastolic_mmhg is None):
            raise ValueError("Record both systolic and diastolic blood pressure together.")
        return self


class VitalPublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str
    admission_id: str | None
    recorded_by: str
    systolic_mmhg: int | None
    diastolic_mmhg: int | None
    pulse_bpm: int | None
    temperature_c: Decimal | None
    respiratory_rate: int | None
    oxygen_saturation: int | None
    height_cm: Decimal | None
    weight_kg: Decimal | None
    notes: str
    recorded_at: datetime


class NursingNoteCreate(BaseModel):
    patient_id: str
    admission_id: str | None = None
    shift: Literal["day", "evening", "night"]
    note: str = Field(min_length=2, max_length=8000)


class NursingNotePublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str
    admission_id: str | None
    author_id: str
    shift: str
    note: str
    created_at: datetime


class NursingTaskCreate(BaseModel):
    patient_id: str
    admission_id: str | None = None
    assigned_to: str | None = None
    title: str = Field(min_length=2, max_length=160)
    notes: str = Field(default="", max_length=2000)
    due_at: datetime | None = None


class NursingTaskUpdate(BaseModel):
    status: Literal["pending", "completed", "cancelled"]


class NursingTaskPublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str
    admission_id: str | None
    assigned_to: str | None
    created_by: str
    title: str
    notes: str
    due_at: datetime | None
    status: str
    completed_by: str | None
    completed_at: datetime | None


class MedicationAdministrationCreate(BaseModel):
    patient_id: str
    admission_id: str | None = None
    medication_label: str = Field(min_length=2, max_length=200)
    dose_text: str = Field(min_length=1, max_length=120)
    status: Literal["administered", "withheld"]
    reason: str = Field(default="", max_length=1000)
    confirmed: bool = False


class MedicationAdministrationPublic(ORMModel):
    id: str
    hospital_id: str
    patient_id: str
    admission_id: str | None
    medication_label: str
    dose_text: str
    status: str
    reason: str
    confirmed_by: str
    confirmed_at: datetime


class MedicineCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    generic_name: str = Field(default="", max_length=160)
    strength: str = Field(default="", max_length=80)
    dosage_form: str = Field(default="tablet", max_length=60)
    unit_price_paise: int = Field(default=0, ge=0, le=100_000_000)
    reorder_level: int = Field(default=0, ge=0, le=1_000_000)


class MedicinePublic(ORMModel):
    id: str
    hospital_id: str
    name: str
    generic_name: str
    strength: str
    dosage_form: str
    unit_price_paise: int
    reorder_level: int
    active: bool


class BatchCreate(BaseModel):
    medicine_id: str = Field(min_length=1, max_length=36)
    batch_number: str = Field(min_length=1, max_length=80)
    expiry_date: date
    quantity_received: int = Field(gt=0, le=1_000_000)
    purchase_price_paise: int = Field(ge=0, le=100_000_000)
    sale_price_paise: int = Field(ge=0, le=100_000_000)


class BatchPublic(ORMModel):
    id: str
    medicine_id: str
    batch_number: str
    expiry_date: date
    quantity_received: int
    quantity_on_hand: int
    purchase_price_paise: int
    sale_price_paise: int


class PrescriptionLineCreate(BaseModel):
    medicine_id: str = Field(min_length=1, max_length=36)
    dose: str = Field(min_length=1, max_length=100)
    route: str = Field(default="oral", max_length=50)
    frequency: str = Field(min_length=1, max_length=100)
    duration_days: int = Field(gt=0, le=365)
    quantity: int = Field(gt=0, le=100_000)
    instructions: str = Field(default="", max_length=1000)


class PrescriptionCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=36)
    appointment_id: str | None = Field(default=None, max_length=36)
    admission_id: str | None = Field(default=None, max_length=36)
    doctor_attested: bool
    lines: list[PrescriptionLineCreate] = Field(min_length=1, max_length=30)


class DispenseCreate(BaseModel):
    pharmacist_confirmed: bool


class LabTestCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    specimen: str = Field(default="blood", max_length=80)
    price_paise: int = Field(default=0, ge=0, le=100_000_000)


class LabTestPublic(ORMModel):
    id: str
    hospital_id: str
    code: str
    name: str
    specimen: str
    price_paise: int
    active: bool


class LabOrderCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=36)
    admission_id: str | None = Field(default=None, max_length=36)
    clinical_notes: str = Field(default="", max_length=2000)
    test_ids: list[str] = Field(min_length=1, max_length=40)


class LabResultCreate(BaseModel):
    result_text: str = Field(min_length=1, max_length=4000)


class LabVerify(BaseModel):
    confirm_release: bool


class InvoiceLineCreate(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    quantity: int = Field(gt=0, le=1_000_000)
    unit_amount_paise: int = Field(ge=0, le=100_000_000)


class InvoiceCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=36)
    admission_id: str | None = Field(default=None, max_length=36)
    lines: list[InvoiceLineCreate] = Field(min_length=1, max_length=100)


class InvoicePublic(ORMModel):
    id: str
    invoice_number: str
    patient_id: str
    admission_id: str | None
    status: str
    total_paise: int
    created_at: datetime
    issued_at: datetime | None


class InvoiceIssue(BaseModel):
    confirm_reviewed: bool


class PaymentCreate(BaseModel):
    amount_paise: int = Field(gt=0, le=1_000_000_000)
    method: Literal["cash", "upi", "card", "bank_transfer", "insurance"]
    reference: str = Field(default="", max_length=120)


class DischargeRequest(BaseModel):
    clinical_summary: str = Field(min_length=10, max_length=5000)
    clinician_confirmed: bool


class DischargeFinalize(BaseModel):
    billing_confirmed: bool


class RadiologyOrderCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=36)
    admission_id: str | None = Field(default=None, max_length=36)
    modality: str = Field(min_length=2, max_length=40)
    procedure_name: str = Field(min_length=2, max_length=160)
    clinical_notes: str = Field(default="", max_length=2000)


class RadiologyReportCreate(BaseModel):
    report_text: str = Field(min_length=10, max_length=8000)


class RadiologyVerify(BaseModel):
    confirm_release: bool


class OTBookingCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=36)
    admission_id: str | None = Field(default=None, max_length=36)
    procedure_name: str = Field(min_length=2, max_length=160)
    starts_at: datetime
    ends_at: datetime
    anesthesia_notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def require_aware_valid_interval(self) -> "OTBookingCreate":
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Operating theatre times must include a timezone.")
        if self.ends_at <= self.starts_at:
            raise ValueError("The end time must be after the start time.")
        return self


class InsuranceClaimCreate(BaseModel):
    invoice_id: str = Field(min_length=1, max_length=36)
    payer_name: str = Field(min_length=2, max_length=160)
    policy_reference: str = Field(default="", max_length=120)
    claimed_paise: int = Field(gt=0, le=2_000_000_000)


class InsuranceSubmit(BaseModel):
    confirm_complete: bool


class InsuranceReview(BaseModel):
    decision: Literal["approved", "denied"]
    approved_paise: int = Field(default=0, ge=0, le=2_000_000_000)
    reviewer_confirmed: bool


class PurchaseOrderLineCreate(BaseModel):
    medicine_id: str = Field(min_length=1, max_length=36)
    quantity_ordered: int = Field(gt=0, le=1_000_000)
    unit_price_paise: int = Field(ge=0, le=100_000_000)


class PurchaseOrderCreate(BaseModel):
    vendor_name: str = Field(min_length=2, max_length=160)
    lines: list[PurchaseOrderLineCreate] = Field(min_length=1, max_length=100)


class PurchaseOrderApprove(BaseModel):
    confirm_approved: bool


class PurchaseReceive(BaseModel):
    batch_number: str = Field(min_length=1, max_length=80)
    expiry_date: date
    quantity: int = Field(gt=0, le=1_000_000)


class AttendanceCreate(BaseModel):
    staff_id: str = Field(min_length=1, max_length=36)
    shift_date: date
    shift_code: str = Field(min_length=2, max_length=40)
    status: Literal["present", "absent", "leave"]
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def validate_shift_times(self) -> "AttendanceCreate":
        if self.check_in_at and self.check_in_at.tzinfo is None:
            raise ValueError("Check-in time must include a timezone.")
        if self.check_out_at and self.check_out_at.tzinfo is None:
            raise ValueError("Check-out time must include a timezone.")
        if self.check_in_at and self.check_out_at and self.check_out_at <= self.check_in_at:
            raise ValueError("Check-out must be after check-in.")
        return self

