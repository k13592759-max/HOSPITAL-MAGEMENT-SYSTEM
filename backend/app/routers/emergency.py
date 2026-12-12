from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import AdmissionStatus, EmergencyCase, IPDAdmission, Patient, Role, User, new_id
from app.schemas import EmergencyClose, EmergencyConvert, EmergencyCreate, EmergencyPublic, EmergencyUpdate
from app.services.audit import log_action

router = APIRouter(prefix="/emergency", tags=["emergency"])
INTAKE = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.NURSE)
CLINICAL = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE)
ADMIN_DOCTOR = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR)


def ensure_patient(db: Session, hospital_id: str, patient_id: str | None) -> Patient | None:
    if patient_id is None:
        return None
    patient = db.scalar(select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found in this hospital.")
    return patient


@router.get("/cases", response_model=list[EmergencyPublic])
def list_cases(
    case_status: str = Query(default="active", alias="status", pattern=r"^(active|closed|all)$"),
    user: User = Depends(require_roles(*INTAKE)),
    db: Session = Depends(get_db),
) -> list[EmergencyCase]:
    statement = select(EmergencyCase).where(EmergencyCase.hospital_id == user.hospital_id)
    if case_status != "all":
        statement = statement.where(EmergencyCase.status == case_status)
    return list(db.scalars(statement.order_by(EmergencyCase.arrival_at.desc()).limit(200)))


@router.post("/cases", response_model=EmergencyPublic, status_code=status.HTTP_201_CREATED)
def register_case(payload: EmergencyCreate, user: User = Depends(require_roles(*INTAKE)), db: Session = Depends(get_db)) -> EmergencyCase:
    patient = ensure_patient(db, user.hospital_id, payload.patient_id)
    case = EmergencyCase(
        hospital_id=user.hospital_id,
        patient_id=patient.id if patient else None,
        patient_name_reported=patient.full_name if patient else payload.patient_name_reported.strip(),
        mobile_reported=patient.mobile if patient else payload.mobile_reported,
        case_number=f"ER-{datetime.now(timezone.utc):%y%m%d}-{new_id()[:6].upper()}",
        chief_complaint=payload.chief_complaint.strip(),
        triage_category="unassigned",
        status="active",
    )
    db.add(case)
    db.flush()
    log_action(db, user, "emergency.registered", "emergency_case", case.id, {"patient_id": case.patient_id})
    db.commit()
    db.refresh(case)
    return case


@router.patch("/cases/{case_id}", response_model=EmergencyPublic)
def update_case(
    case_id: str,
    payload: EmergencyUpdate,
    user: User = Depends(require_roles(*CLINICAL)),
    db: Session = Depends(get_db),
) -> EmergencyCase:
    case = db.scalar(select(EmergencyCase).where(EmergencyCase.id == case_id, EmergencyCase.hospital_id == user.hospital_id))
    if case is None or case.status != "active":
        raise HTTPException(status_code=404, detail="Active emergency case not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "patient_id" in changes and changes["patient_id"]:
        patient = ensure_patient(db, user.hospital_id, changes["patient_id"])
        assert patient is not None
        case.patient_id = patient.id
        case.patient_name_reported = patient.full_name
        case.mobile_reported = patient.mobile
        changes.pop("patient_id")
    if "assigned_doctor_id" in changes and changes["assigned_doctor_id"]:
        doctor = db.scalar(select(User).where(User.id == changes["assigned_doctor_id"], User.hospital_id == user.hospital_id, User.role == Role.DOCTOR))
        if doctor is None:
            raise HTTPException(status_code=404, detail="Doctor not found in this hospital.")
    if "assigned_nurse_id" in changes and changes["assigned_nurse_id"]:
        nurse = db.scalar(select(User).where(User.id == changes["assigned_nurse_id"], User.hospital_id == user.hospital_id, User.role == Role.NURSE))
        if nurse is None:
            raise HTTPException(status_code=404, detail="Nurse not found in this hospital.")
    for field, value in changes.items():
        setattr(case, field, value)
    log_action(db, user, "emergency.updated", "emergency_case", case.id, {"fields": sorted(changes)})
    db.commit()
    db.refresh(case)
    return case


@router.post("/cases/{case_id}/convert", response_model=EmergencyPublic)
def convert_to_admission(
    case_id: str,
    payload: EmergencyConvert,
    user: User = Depends(require_roles(*ADMIN_DOCTOR)),
    db: Session = Depends(get_db),
) -> EmergencyCase:
    case = db.scalar(select(EmergencyCase).where(EmergencyCase.id == case_id, EmergencyCase.hospital_id == user.hospital_id).with_for_update())
    admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == payload.admission_id, IPDAdmission.hospital_id == user.hospital_id))
    if case is None or case.status != "active":
        raise HTTPException(status_code=404, detail="Active emergency case not found.")
    if admission is None or admission.status not in (AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING):
        raise HTTPException(status_code=404, detail="Active admission not found in this hospital.")
    if case.patient_id is None or case.patient_id != admission.patient_id:
        raise HTTPException(status_code=409, detail="Link this emergency case to the admitted patient before conversion.")
    case.converted_admission_id = admission.id
    case.disposition = "admitted"
    case.status = "closed"
    case.closed_at = datetime.now(timezone.utc)
    log_action(db, user, "emergency.converted_to_ipd", "emergency_case", case.id, {"admission_id": admission.id})
    db.commit()
    db.refresh(case)
    return case


@router.post("/cases/{case_id}/close", response_model=EmergencyPublic)
def close_case(
    case_id: str,
    payload: EmergencyClose,
    user: User = Depends(require_roles(*ADMIN_DOCTOR)),
    db: Session = Depends(get_db),
) -> EmergencyCase:
    if payload.disposition == "admitted":
        raise HTTPException(status_code=409, detail="Use the admission conversion workflow to close an admitted case.")
    case = db.scalar(select(EmergencyCase).where(EmergencyCase.id == case_id, EmergencyCase.hospital_id == user.hospital_id))
    if case is None or case.status != "active":
        raise HTTPException(status_code=404, detail="Active emergency case not found.")
    case.status = "closed"
    case.disposition = payload.disposition
    case.emergency_notes = f"{case.emergency_notes}\nClosure: {payload.note.strip()}".strip()
    case.closed_at = datetime.now(timezone.utc)
    log_action(db, user, "emergency.closed", "emergency_case", case.id, {"disposition": payload.disposition})
    db.commit()
    db.refresh(case)
    return case

