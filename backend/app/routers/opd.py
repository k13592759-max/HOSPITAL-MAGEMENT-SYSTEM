from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database import get_db
from app.dependencies import require_roles
from app.models import Appointment, AppointmentStatus, DailyTokenSequence, Department, Patient, Role, User
from app.schemas import AppointmentCreate, AppointmentPublic, ConsultationUpdate
from app.services.audit import log_action

router = APIRouter(prefix="/opd", tags=["outpatient"])
FRONT_DESK = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.NURSE)
CLINICAL = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR)


def next_token(db: Session, hospital_id: str, department_id: str, service_date: date) -> int:
    values = {
        "hospital_id": hospital_id,
        "department_id": department_id,
        "service_date": service_date,
        "next_number": 2,
    }
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    statement = insert(DailyTokenSequence).values(**values)
    statement = statement.on_conflict_do_update(
        index_elements=["hospital_id", "department_id", "service_date"],
        set_={"next_number": DailyTokenSequence.next_number + 1},
    ).returning(DailyTokenSequence.next_number)
    allocated_next = db.scalar(statement)
    return int(allocated_next) - 1


@router.get("/queue", response_model=list[AppointmentPublic])
def get_queue(
    service_date: date = Query(default_factory=date.today),
    user: User = Depends(require_roles(*FRONT_DESK)),
    db: Session = Depends(get_db),
) -> list[Appointment]:
    return list(
        db.scalars(
            select(Appointment)
            .options(joinedload(Appointment.patient), joinedload(Appointment.department))
            .where(Appointment.hospital_id == user.hospital_id, Appointment.service_date == service_date)
            .order_by(Appointment.department_id, Appointment.token_number)
        )
    )


@router.post("/appointments", response_model=AppointmentPublic, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreate,
    user: User = Depends(require_roles(*FRONT_DESK)),
    db: Session = Depends(get_db),
) -> Appointment:
    patient = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.hospital_id == user.hospital_id))
    department = db.scalar(select(Department).where(Department.id == payload.department_id, Department.hospital_id == user.hospital_id))
    if not patient or not department:
        raise HTTPException(status_code=404, detail="Patient or department not found in this hospital.")
    if payload.doctor_id:
        doctor = db.scalar(select(User).where(User.id == payload.doctor_id, User.hospital_id == user.hospital_id, User.role == Role.DOCTOR))
        if not doctor:
            raise HTTPException(status_code=404, detail="Doctor not found in this hospital.")
    token_number = next_token(db, user.hospital_id, department.id, payload.service_date)
    appointment = Appointment(
        hospital_id=user.hospital_id,
        patient_id=patient.id,
        department_id=department.id,
        doctor_id=payload.doctor_id,
        service_date=payload.service_date,
        scheduled_at=payload.scheduled_at,
        token_number=token_number,
        visit_type=payload.visit_type,
        status=AppointmentStatus.WAITING,
        reason=payload.reason.strip(),
        created_by=user.id,
    )
    db.add(appointment)
    db.flush()
    log_action(db, user, "opd.registered", "appointment", appointment.id, {"token_number": token_number})
    db.commit()
    return db.scalar(
        select(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.department))
        .where(Appointment.id == appointment.id)
    )


@router.patch("/appointments/{appointment_id}", response_model=AppointmentPublic)
def update_consultation(
    appointment_id: str,
    payload: ConsultationUpdate,
    user: User = Depends(require_roles(*CLINICAL)),
    db: Session = Depends(get_db),
) -> Appointment:
    appointment = db.scalar(
        select(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.department))
        .where(Appointment.id == appointment_id, Appointment.hospital_id == user.hospital_id)
    )
    if appointment is None:
        raise HTTPException(status_code=404, detail="OPD visit not found.")
    if payload.doctor_id and user.role == Role.DOCTOR and payload.doctor_id != user.id:
        raise HTTPException(status_code=403, detail="Doctors can only assign their own user to the visit.")
    if user.role == Role.DOCTOR and appointment.doctor_id not in (None, user.id):
        raise HTTPException(status_code=403, detail="This visit is assigned to another doctor.")
    changes = payload.model_dump(exclude_unset=True)
    if user.role == Role.DOCTOR and appointment.doctor_id is None:
        appointment.doctor_id = user.id
    for field, value in changes.items():
        setattr(appointment, field, value)
    log_action(db, user, "opd.consultation_updated", "appointment", appointment.id, {"fields": sorted(changes)})
    db.commit()
    db.refresh(appointment)
    return appointment

