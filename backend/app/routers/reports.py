import csv
from datetime import date, datetime, time, timedelta, timezone
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import Appointment, EmergencyCase, IPDAdmission, Invoice, LabOrder, OTBooking, Patient, Payment, RadiologyOrder, Role, User

router = APIRouter(prefix="/reports", tags=["reports"])
FINANCE = {Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.BILLING_EXECUTIVE, Role.ACCOUNTANT}


def report_data(db: Session, user: User, start_date: date, end_date: date) -> dict[str, object]:
    start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    hospital = user.hospital_id
    data: dict[str, object] = {
        "from_date": start_date,
        "to_date": end_date,
        "patients_registered": int(db.scalar(select(func.count(Patient.id)).where(Patient.hospital_id == hospital, Patient.created_at >= start, Patient.created_at < end)) or 0),
        "opd_visits": int(db.scalar(select(func.count(Appointment.id)).where(Appointment.hospital_id == hospital, Appointment.service_date >= start_date, Appointment.service_date <= end_date)) or 0),
        "ipd_admissions": int(db.scalar(select(func.count(IPDAdmission.id)).where(IPDAdmission.hospital_id == hospital, IPDAdmission.admitted_at >= start, IPDAdmission.admitted_at < end)) or 0),
        "discharges": int(db.scalar(select(func.count(IPDAdmission.id)).where(IPDAdmission.hospital_id == hospital, IPDAdmission.discharged_at >= start, IPDAdmission.discharged_at < end)) or 0),
        "emergency_cases": int(db.scalar(select(func.count(EmergencyCase.id)).where(EmergencyCase.hospital_id == hospital, EmergencyCase.arrival_at >= start, EmergencyCase.arrival_at < end)) or 0),
        "lab_orders": int(db.scalar(select(func.count(LabOrder.id)).where(LabOrder.hospital_id == hospital, LabOrder.created_at >= start, LabOrder.created_at < end)) or 0),
        "radiology_orders": int(db.scalar(select(func.count(RadiologyOrder.id)).where(RadiologyOrder.hospital_id == hospital, RadiologyOrder.created_at >= start, RadiologyOrder.created_at < end)) or 0),
        "ot_bookings": int(db.scalar(select(func.count(OTBooking.id)).where(OTBooking.hospital_id == hospital, OTBooking.created_at >= start, OTBooking.created_at < end)) or 0),
    }
    if user.role in FINANCE:
        data["invoiced_paise"] = int(db.scalar(select(func.coalesce(func.sum(Invoice.total_paise), 0)).where(Invoice.hospital_id == hospital, Invoice.issued_at >= start, Invoice.issued_at < end, Invoice.status != "draft")) or 0)
        data["collected_paise"] = int(db.scalar(select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(Payment.hospital_id == hospital, Payment.received_at >= start, Payment.received_at < end)) or 0)
    return data


def validated_dates(from_date: date, to_date: date) -> None:
    if to_date < from_date:
        raise HTTPException(status_code=422, detail="End date must be on or after the start date.")
    if (to_date - from_date).days > 366:
        raise HTTPException(status_code=422, detail="Report range cannot exceed 367 calendar days.")


@router.get("/operations")
def operations_report(
    from_date: date = Query(),
    to_date: date = Query(),
    user: User = Depends(require_roles(*tuple(Role))),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    validated_dates(from_date, to_date)
    return report_data(db, user, from_date, to_date)


@router.get("/operations.csv")
def operations_csv(
    from_date: date = Query(),
    to_date: date = Query(),
    user: User = Depends(require_roles(*tuple(Role))),
    db: Session = Depends(get_db),
) -> Response:
    validated_dates(from_date, to_date)
    data = report_data(db, user, from_date, to_date)
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["metric", "value"])
    for key, value in data.items():
        writer.writerow([key, value.isoformat() if isinstance(value, (date, datetime)) else value])
    filename = f"smartcare-operations-{from_date.isoformat()}-{to_date.isoformat()}.csv"
    return Response(content=output.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})
