from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import AdmissionStatus, Hospital, IPDAdmission, OTBooking, Patient, RadiologyOrder, Role, User
from app.schemas import OTBookingCreate, RadiologyOrderCreate, RadiologyReportCreate, RadiologyVerify
from app.services.audit import log_action

router = APIRouter(tags=["radiology and operating theatre"])
ADMIN = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)


def validate_patient_stay(db: Session, hospital_id: str, patient_id: str, admission_id: str | None) -> Patient:
    patient = db.scalar(select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found in this hospital.")
    if admission_id:
        admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == admission_id, IPDAdmission.hospital_id == hospital_id, IPDAdmission.patient_id == patient.id, IPDAdmission.status.in_([AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING])))
        if admission is None:
            raise HTTPException(status_code=404, detail="Active admission not found for this patient.")
    return patient


@router.get("/radiology/orders")
def list_radiology_orders(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    orders = db.scalars(select(RadiologyOrder).where(RadiologyOrder.hospital_id == user.hospital_id).order_by(RadiologyOrder.created_at.desc()).limit(200)).all()
    result = []
    for order in orders:
        patient = db.get(Patient, order.patient_id)
        result.append({"id": order.id, "patient_id": order.patient_id, "patient_name": patient.full_name if patient else "Unknown", "uhid": patient.uhid if patient else "", "modality": order.modality, "procedure_name": order.procedure_name, "clinical_notes": order.clinical_notes, "status": order.status, "report_text": order.report_text, "reported_by": order.reported_by, "verified_by": order.verified_by, "created_at": order.created_at})
    return result


@router.post("/radiology/orders", status_code=201)
def create_radiology_order(payload: RadiologyOrderCreate, user: User = Depends(require_roles(Role.DOCTOR, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    patient = validate_patient_stay(db, user.hospital_id, payload.patient_id, payload.admission_id)
    order = RadiologyOrder(hospital_id=user.hospital_id, patient_id=patient.id, requested_by=user.id, **payload.model_dump(exclude={"patient_id"}))
    db.add(order)
    db.flush()
    log_action(db, user, "radiology.order_created", "radiology_order", order.id, {"modality": order.modality})
    db.commit()
    return {"id": order.id, "status": order.status, "patient_id": order.patient_id}


@router.post("/radiology/orders/{order_id}/perform")
def perform_radiology(order_id: str, user: User = Depends(require_roles(Role.RADIOLOGIST, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    order = db.scalar(select(RadiologyOrder).where(RadiologyOrder.id == order_id, RadiologyOrder.hospital_id == user.hospital_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Radiology order not found in this hospital.")
    if order.status != "ordered":
        raise HTTPException(status_code=409, detail="Only an ordered study can be marked performed.")
    order.status = "performed"
    order.performed_at = datetime.now(timezone.utc)
    log_action(db, user, "radiology.study_performed", "radiology_order", order.id)
    db.commit()
    return {"id": order.id, "status": order.status}


@router.put("/radiology/orders/{order_id}/report")
def enter_radiology_report(order_id: str, payload: RadiologyReportCreate, user: User = Depends(require_roles(Role.RADIOLOGIST, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    order = db.scalar(select(RadiologyOrder).where(RadiologyOrder.id == order_id, RadiologyOrder.hospital_id == user.hospital_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Radiology order not found in this hospital.")
    if order.status != "performed":
        raise HTTPException(status_code=409, detail="A radiology report can be entered only after staff records the study as performed.")
    order.status = "report_entered"
    order.report_text = payload.report_text.strip()
    order.reported_by = user.id
    order.reported_at = datetime.now(timezone.utc)
    log_action(db, user, "radiology.report_entered", "radiology_order", order.id)
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/radiology/orders/{order_id}/verify")
def verify_radiology_report(order_id: str, payload: RadiologyVerify, user: User = Depends(require_roles(Role.DOCTOR, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.confirm_release:
        raise HTTPException(status_code=400, detail="Explicit report review is required before release.")
    order = db.scalar(select(RadiologyOrder).where(RadiologyOrder.id == order_id, RadiologyOrder.hospital_id == user.hospital_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Radiology order not found in this hospital.")
    if order.status != "report_entered" or not order.report_text:
        raise HTTPException(status_code=409, detail="Only a completed report can be reviewed and released.")
    if order.reported_by == user.id:
        raise HTTPException(status_code=403, detail="The report author cannot review and release their own report.")
    order.status = "verified"
    order.verified_by = user.id
    order.verified_at = datetime.now(timezone.utc)
    log_action(db, user, "radiology.report_verified", "radiology_order", order.id)
    db.commit()
    return {"id": order.id, "status": order.status}


@router.get("/ot/bookings")
def list_ot_bookings(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    bookings = db.scalars(select(OTBooking).where(OTBooking.hospital_id == user.hospital_id).order_by(OTBooking.starts_at).limit(200)).all()
    return [{"id": booking.id, "patient_id": booking.patient_id, "patient_name": db.get(Patient, booking.patient_id).full_name, "admission_id": booking.admission_id, "procedure_name": booking.procedure_name, "starts_at": booking.starts_at, "ends_at": booking.ends_at, "status": booking.status} for booking in bookings]


@router.post("/ot/bookings", status_code=201)
def create_ot_booking(payload: OTBookingCreate, user: User = Depends(require_roles(Role.DOCTOR, Role.OT_STAFF, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    patient = validate_patient_stay(db, user.hospital_id, payload.patient_id, payload.admission_id)
    if (payload.ends_at - payload.starts_at).total_seconds() > 24 * 60 * 60:
        raise HTTPException(status_code=422, detail="A theatre booking cannot exceed 24 hours.")
    starts_at = payload.starts_at.astimezone(timezone.utc)
    ends_at = payload.ends_at.astimezone(timezone.utc)
    db.scalar(select(Hospital.id).where(Hospital.id == user.hospital_id).with_for_update())
    collision = db.scalar(select(OTBooking.id).where(OTBooking.hospital_id == user.hospital_id, OTBooking.status == "scheduled", OTBooking.starts_at < ends_at, OTBooking.ends_at > starts_at).limit(1))
    if collision:
        raise HTTPException(status_code=409, detail="Operating theatre time overlaps another scheduled booking.")
    booking = OTBooking(hospital_id=user.hospital_id, patient_id=patient.id, requested_by=user.id, admission_id=payload.admission_id, procedure_name=payload.procedure_name, starts_at=starts_at, ends_at=ends_at, anesthesia_notes=payload.anesthesia_notes)
    db.add(booking)
    db.flush()
    log_action(db, user, "ot.booking_created", "ot_booking", booking.id, {"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()})
    db.commit()
    return {"id": booking.id, "status": booking.status}


@router.post("/ot/bookings/{booking_id}/cancel")
def cancel_ot_booking(booking_id: str, user: User = Depends(require_roles(Role.OT_STAFF, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    booking = db.scalar(select(OTBooking).where(OTBooking.id == booking_id, OTBooking.hospital_id == user.hospital_id).with_for_update())
    if booking is None:
        raise HTTPException(status_code=404, detail="Theatre booking not found in this hospital.")
    if booking.status != "scheduled":
        raise HTTPException(status_code=409, detail="Only scheduled bookings can be cancelled.")
    booking.status = "cancelled"
    log_action(db, user, "ot.booking_cancelled", "ot_booking", booking.id)
    db.commit()
    return {"id": booking.id, "status": booking.status}
