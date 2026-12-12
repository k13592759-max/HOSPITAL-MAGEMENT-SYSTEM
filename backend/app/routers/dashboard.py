from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import (
    AdmissionStatus,
    Appointment,
    AppointmentStatus,
    Bed,
    BedStatus,
    EmergencyCase,
    IPDAdmission,
    Patient,
    Role,
    User,
)
from app.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(day: date = Query(default_factory=date.today), user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> DashboardSummary:
    hospital_id = user.hospital_id
    is_clinic = user.organization_type == "clinic"
    return DashboardSummary(
        total_patients=db.scalar(select(func.count(Patient.id)).where(Patient.hospital_id == hospital_id)) or 0,
        opd_today=db.scalar(select(func.count(Appointment.id)).where(Appointment.hospital_id == hospital_id, Appointment.service_date == day)) or 0,
        ipd_current=(db.scalar(select(func.count(IPDAdmission.id)).where(IPDAdmission.hospital_id == hospital_id, IPDAdmission.status.in_([AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING]))) or 0) if not is_clinic else 0,
        available_beds=(db.scalar(select(func.count(Bed.id)).where(Bed.hospital_id == hospital_id, Bed.status == BedStatus.AVAILABLE)) or 0) if not is_clinic else 0,
        occupied_beds=(db.scalar(select(func.count(Bed.id)).where(Bed.hospital_id == hospital_id, Bed.status == BedStatus.OCCUPIED)) or 0) if not is_clinic else 0,
        pending_opd=db.scalar(select(func.count(Appointment.id)).where(Appointment.hospital_id == hospital_id, Appointment.service_date == day, Appointment.status.in_([AppointmentStatus.WAITING, AppointmentStatus.SCHEDULED]))) or 0,
        emergency_active=(db.scalar(select(func.count(EmergencyCase.id)).where(EmergencyCase.hospital_id == hospital_id, EmergencyCase.status == "active")) or 0) if not is_clinic else 0,
        completed_opd=db.scalar(select(func.count(Appointment.id)).where(Appointment.hospital_id == hospital_id, Appointment.service_date == day, Appointment.status == AppointmentStatus.COMPLETED)) or 0,
        active_doctors=db.scalar(select(func.count(User.id)).where(User.hospital_id == hospital_id, User.role == Role.DOCTOR, User.active.is_(True))) or 0,
    )


@router.get("/trends")
def trends(days: int = Query(default=7, ge=7, le=30), user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, int | str]]:
    start = date.today() - timedelta(days=days - 1)
    counts = dict(
        db.execute(
            select(Appointment.service_date, func.count(Appointment.id))
            .where(Appointment.hospital_id == user.hospital_id, Appointment.service_date >= start)
            .group_by(Appointment.service_date)
        ).all()
    )
    return [
        {"date": (start + timedelta(days=index)).isoformat(), "opd": int(counts.get(start + timedelta(days=index), 0))}
        for index in range(days)
    ]

