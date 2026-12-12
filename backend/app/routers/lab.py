from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import AdmissionStatus, IPDAdmission, LabOrder, LabOrderLine, LabTest, Patient, Role, User
from app.schemas import LabOrderCreate, LabResultCreate, LabTestCreate, LabTestPublic, LabVerify
from app.services.audit import log_action

router = APIRouter(prefix="/lab", tags=["laboratory"])
ADMIN = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)


@router.get("/tests", response_model=list[LabTestPublic])
def list_tests(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[LabTest]:
    return list(db.scalars(select(LabTest).where(LabTest.hospital_id == user.hospital_id, LabTest.active.is_(True)).order_by(LabTest.name)))


@router.post("/tests", status_code=201, response_model=LabTestPublic)
def create_test(payload: LabTestCreate, user: User = Depends(require_roles(*ADMIN, Role.LAB_TECHNICIAN)), db: Session = Depends(get_db)) -> LabTest:
    test = LabTest(hospital_id=user.hospital_id, **payload.model_dump())
    db.add(test)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="A lab test with this code already exists.") from error
    db.refresh(test)
    log_action(db, user, "lab.test_created", "lab_test", test.id)
    db.commit()
    return test


@router.get("/orders")
def list_orders(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    orders = db.scalars(select(LabOrder).where(LabOrder.hospital_id == user.hospital_id).order_by(LabOrder.created_at.desc()).limit(100)).all()
    result = []
    for order in orders:
        patient = db.get(Patient, order.patient_id)
        lines = db.scalars(select(LabOrderLine).where(LabOrderLine.order_id == order.id)).all()
        line_results = []
        for line in lines:
            test = db.get(LabTest, line.test_id)
            line_results.append({"id": line.id, "test_id": line.test_id, "name": test.name if test else "Unavailable", "specimen": test.specimen if test else "", "result_text": line.result_text, "entered_by": line.entered_by, "entered_at": line.entered_at, "verified_at": line.verified_at})
        result.append({"id": order.id, "patient_id": order.patient_id, "patient_name": patient.full_name if patient else "Unknown", "uhid": patient.uhid if patient else "", "status": order.status, "clinical_notes": order.clinical_notes, "created_at": order.created_at, "lines": line_results})
    return result


@router.post("/orders", status_code=201)
def create_order(payload: LabOrderCreate, user: User = Depends(require_roles(Role.DOCTOR, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    patient = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.hospital_id == user.hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found in this hospital.")
    if payload.admission_id:
        admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == payload.admission_id, IPDAdmission.hospital_id == user.hospital_id, IPDAdmission.patient_id == patient.id, IPDAdmission.status.in_([AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING])))
        if admission is None:
            raise HTTPException(status_code=404, detail="Active admission not found for this patient.")
    unique_ids = set(payload.test_ids)
    tests = db.scalars(select(LabTest).where(LabTest.hospital_id == user.hospital_id, LabTest.active.is_(True), LabTest.id.in_(unique_ids))).all()
    if len(tests) != len(unique_ids):
        raise HTTPException(status_code=404, detail="One or more lab tests are inactive or outside this hospital.")
    order = LabOrder(hospital_id=user.hospital_id, patient_id=patient.id, admission_id=payload.admission_id, ordered_by=user.id, clinical_notes=payload.clinical_notes.strip())
    db.add(order)
    db.flush()
    for test_id in payload.test_ids:
        db.add(LabOrderLine(order_id=order.id, test_id=test_id))
    log_action(db, user, "lab.order_created", "lab_order", order.id, {"test_count": len(payload.test_ids)})
    db.commit()
    return {"id": order.id, "status": order.status, "patient_id": patient.id, "test_count": len(payload.test_ids)}


@router.post("/orders/{order_id}/collect-sample")
def collect_sample(order_id: str, user: User = Depends(require_roles(Role.LAB_TECHNICIAN, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    order = db.scalar(select(LabOrder).where(LabOrder.id == order_id, LabOrder.hospital_id == user.hospital_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Lab order not found in this hospital.")
    if order.status != "ordered":
        raise HTTPException(status_code=409, detail="Only an uncollected lab order can move to sample collection.")
    order.status = "in_progress"
    log_action(db, user, "lab.sample_collected", "lab_order", order.id)
    db.commit()
    return {"id": order.id, "status": order.status}


@router.put("/orders/{order_id}/lines/{line_id}/result")
def enter_result(order_id: str, line_id: str, payload: LabResultCreate, user: User = Depends(require_roles(Role.LAB_TECHNICIAN, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    order = db.scalar(select(LabOrder).where(LabOrder.id == order_id, LabOrder.hospital_id == user.hospital_id).with_for_update())
    line = db.scalar(select(LabOrderLine).where(LabOrderLine.id == line_id, LabOrderLine.order_id == order_id))
    if order is None or line is None:
        raise HTTPException(status_code=404, detail="Lab order line not found in this hospital.")
    if order.status != "in_progress" or line.verified_at is not None:
        raise HTTPException(status_code=409, detail="Results can be entered only after sample collection and before verification.")
    line.result_text = payload.result_text.strip()
    line.entered_by = user.id
    line.entered_at = datetime.now(timezone.utc)
    log_action(db, user, "lab.result_entered", "lab_order_line", line.id, {"order_id": order.id})
    db.commit()
    return {"id": line.id, "entered": True, "verified": False}


@router.post("/orders/{order_id}/verify")
def verify_order(order_id: str, payload: LabVerify, user: User = Depends(require_roles(Role.DOCTOR, Role.LAB_TECHNICIAN, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.confirm_release:
        raise HTTPException(status_code=400, detail="Explicit authorized result review is required before release.")
    order = db.scalar(select(LabOrder).where(LabOrder.id == order_id, LabOrder.hospital_id == user.hospital_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Lab order not found in this hospital.")
    lines = db.scalars(select(LabOrderLine).where(LabOrderLine.order_id == order.id).with_for_update()).all()
    if order.status != "in_progress" or not lines or any(not line.result_text.strip() for line in lines):
        raise HTTPException(status_code=409, detail="Every ordered test needs a result before release.")
    if any(line.entered_by == user.id for line in lines):
        raise HTTPException(status_code=403, detail="A result author cannot verify and release their own order.")
    now = datetime.now(timezone.utc)
    for line in lines:
        line.verified_by = user.id
        line.verified_at = now
    order.status = "verified"
    log_action(db, user, "lab.order_verified", "lab_order", order.id, {"line_count": len(lines)})
    db.commit()
    return {"id": order.id, "status": order.status, "released_at": now}
