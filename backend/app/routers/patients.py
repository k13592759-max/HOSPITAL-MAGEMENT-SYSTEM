from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from datetime import date

from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import AuditLog, Patient, Role, User
from app.schemas import PatientCreate, PatientPublic
from app.services.audit import log_action

router = APIRouter(prefix="/patients", tags=["patients"])
CREATE_ROLES = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.NURSE)
READ_ROLES = tuple(Role)


def make_uhid(db: Session, hospital_id: str) -> str:
    # Random suffix avoids a count-then-insert race when multiple receptionists register patients.
    import uuid

    return f"SC-{date.today():%y%m%d}-{uuid.uuid4().hex[:6].upper()}"


@router.get("", response_model=list[PatientPublic])
def search_patients(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_roles(*READ_ROLES)),
    db: Session = Depends(get_db),
) -> list[Patient]:
    statement = select(Patient).where(Patient.hospital_id == user.hospital_id)
    term = q.strip()
    if term:
        like = f"%{term}%"
        statement = statement.where(or_(Patient.uhid.ilike(like), Patient.full_name.ilike(like), Patient.mobile.ilike(like)))
    return list(db.scalars(statement.order_by(Patient.created_at.desc()).limit(limit)))


@router.post("", response_model=PatientPublic, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    user: User = Depends(require_roles(*CREATE_ROLES)),
    db: Session = Depends(get_db),
) -> Patient:
    normalized_phone = payload.mobile
    duplicate = db.scalar(
        select(Patient).where(Patient.hospital_id == user.hospital_id, Patient.mobile == normalized_phone).limit(1)
    )
    if duplicate and not payload.allow_duplicate_phone:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "duplicate_warning",
                "message": "A patient with this mobile number already exists. Review the record before creating another.",
                "possible_match": {"id": duplicate.id, "uhid": duplicate.uhid, "full_name": duplicate.full_name},
                "action": "Resubmit with allow_duplicate_phone=true only after confirming this is a different person.",
            },
        )
    patient = Patient(
        hospital_id=user.hospital_id,
        uhid=make_uhid(db, user.hospital_id),
        full_name=payload.full_name.strip(),
        mobile=normalized_phone,
        date_of_birth=payload.date_of_birth,
        age_years=payload.age_years,
        gender=payload.gender,
        address=payload.address.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        emergency_contact=payload.emergency_contact,
        blood_group=payload.blood_group,
        allergies=payload.allergies.strip(),
        medical_history=payload.medical_history.strip(),
        created_by=user.id,
    )
    db.add(patient)
    db.flush()
    log_action(db, user, "patient.created", "patient", patient.id, {"uhid": patient.uhid})
    db.commit()
    db.refresh(patient)
    return patient


@router.get("/{patient_id}", response_model=PatientPublic)
def get_patient(patient_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Patient:
    patient = db.scalar(select(Patient).where(Patient.id == patient_id, Patient.hospital_id == user.hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found.")
    log_action(db, user, "patient.viewed", "patient", patient.id)
    db.commit()
    return patient

