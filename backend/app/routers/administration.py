from datetime import datetime, timezone, date
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    InsuranceClaim, Invoice, Medicine, MedicineBatch, Patient, PurchaseOrder, PurchaseOrderLine,
    Role, StaffAttendance, StockMovement, User,
)
from app.schemas import (
    AttendanceCreate, InsuranceClaimCreate, InsuranceReview, InsuranceSubmit,
    PurchaseOrderApprove, PurchaseOrderCreate, PurchaseReceive,
)
from app.services.audit import log_action

router = APIRouter(tags=["insurance, procurement and HR"])
ADMIN = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)
FINANCE = (*ADMIN, Role.BILLING_EXECUTIVE, Role.ACCOUNTANT)
STORE = (*ADMIN, Role.STORE_MANAGER, Role.PHARMACIST)


@router.get("/insurance/claims")
def list_claims(user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    claims = db.scalars(select(InsuranceClaim).where(InsuranceClaim.hospital_id == user.hospital_id).order_by(InsuranceClaim.created_at.desc()).limit(200)).all()
    result = []
    for claim in claims:
        invoice = db.get(Invoice, claim.invoice_id)
        patient = db.get(Patient, invoice.patient_id) if invoice else None
        result.append({"id": claim.id, "claim_number": claim.claim_number, "invoice_id": claim.invoice_id, "invoice_number": invoice.invoice_number if invoice else "", "patient_name": patient.full_name if patient else "Unknown", "payer_name": claim.payer_name, "policy_reference": claim.policy_reference, "claimed_paise": claim.claimed_paise, "approved_paise": claim.approved_paise, "status": claim.status, "created_at": claim.created_at})
    return result


@router.post("/insurance/claims", status_code=201)
def create_claim(payload: InsuranceClaimCreate, user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> dict[str, object]:
    invoice = db.scalar(select(Invoice).where(Invoice.id == payload.invoice_id, Invoice.hospital_id == user.hospital_id))
    if invoice is None or invoice.status not in ("issued", "partially_paid"):
        raise HTTPException(status_code=404, detail="An issued invoice was not found in this hospital.")
    claims_total = int(db.scalar(select(func.coalesce(func.sum(InsuranceClaim.claimed_paise), 0)).where(InsuranceClaim.hospital_id == user.hospital_id, InsuranceClaim.invoice_id == invoice.id, InsuranceClaim.status != "denied")) or 0)
    if claims_total + payload.claimed_paise > invoice.total_paise:
        raise HTTPException(status_code=409, detail="Claimed amount would exceed the invoice total.")
    claim = InsuranceClaim(hospital_id=user.hospital_id, invoice_id=invoice.id, claim_number=f"CL-{datetime.now(timezone.utc):%y%m%d}-{uuid4().hex[:6].upper()}", payer_name=payload.payer_name.strip(), policy_reference=payload.policy_reference.strip(), claimed_paise=payload.claimed_paise, submitted_by=user.id)
    db.add(claim)
    db.flush()
    log_action(db, user, "insurance.claim_created", "insurance_claim", claim.id, {"invoice_id": invoice.id, "claimed_paise": claim.claimed_paise})
    db.commit()
    return {"id": claim.id, "claim_number": claim.claim_number, "status": claim.status}


@router.post("/insurance/claims/{claim_id}/submit")
def submit_claim(claim_id: str, payload: InsuranceSubmit, user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.confirm_complete:
        raise HTTPException(status_code=400, detail="Confirm the payer details and supporting documents are complete before submission.")
    claim = db.scalar(select(InsuranceClaim).where(InsuranceClaim.id == claim_id, InsuranceClaim.hospital_id == user.hospital_id).with_for_update())
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found in this hospital.")
    if claim.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft claims can be submitted.")
    claim.status = "submitted"
    claim.submitted_at = datetime.now(timezone.utc)
    log_action(db, user, "insurance.claim_submitted", "insurance_claim", claim.id)
    db.commit()
    return {"id": claim.id, "status": claim.status}


@router.post("/insurance/claims/{claim_id}/review")
def review_claim(claim_id: str, payload: InsuranceReview, user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.reviewer_confirmed:
        raise HTTPException(status_code=400, detail="Explicit reviewer confirmation is required.")
    claim = db.scalar(select(InsuranceClaim).where(InsuranceClaim.id == claim_id, InsuranceClaim.hospital_id == user.hospital_id).with_for_update())
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found in this hospital.")
    if claim.status != "submitted":
        raise HTTPException(status_code=409, detail="Only a submitted claim can be reviewed.")
    if payload.decision == "approved" and not 0 <= payload.approved_paise <= claim.claimed_paise:
        raise HTTPException(status_code=422, detail="Approved amount cannot exceed the claimed amount.")
    if payload.decision == "denied" and payload.approved_paise != 0:
        raise HTTPException(status_code=422, detail="A denied claim must have an approved amount of zero.")
    claim.status = payload.decision
    claim.approved_paise = payload.approved_paise
    claim.reviewed_by = user.id
    claim.reviewed_at = datetime.now(timezone.utc)
    log_action(db, user, "insurance.claim_reviewed", "insurance_claim", claim.id, {"decision": claim.status, "approved_paise": claim.approved_paise})
    db.commit()
    return {"id": claim.id, "status": claim.status, "approved_paise": claim.approved_paise, "invoice_paid": False}


@router.get("/procurement/orders")
def list_purchase_orders(user: User = Depends(require_roles(*STORE)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    orders = db.scalars(select(PurchaseOrder).where(PurchaseOrder.hospital_id == user.hospital_id).order_by(PurchaseOrder.created_at.desc()).limit(200)).all()
    return [{"id": order.id, "order_number": order.order_number, "vendor_name": order.vendor_name, "status": order.status, "created_by": order.created_by, "lines": [{"id": line.id, "medicine_id": line.medicine_id, "medicine_name": (db.get(Medicine, line.medicine_id).name if db.get(Medicine, line.medicine_id) else "Unavailable"), "quantity_ordered": line.quantity_ordered, "quantity_received": line.quantity_received, "unit_price_paise": line.unit_price_paise} for line in db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == order.id)).all()]} for order in orders]


@router.post("/procurement/orders", status_code=201)
def create_purchase_order(payload: PurchaseOrderCreate, user: User = Depends(require_roles(Role.STORE_MANAGER, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    medicine_ids = {line.medicine_id for line in payload.lines}
    medicines = db.scalars(select(Medicine).where(Medicine.hospital_id == user.hospital_id, Medicine.active.is_(True), Medicine.id.in_(medicine_ids))).all()
    if len(medicines) != len(medicine_ids):
        raise HTTPException(status_code=404, detail="One or more medicines are inactive or outside this hospital.")
    order = PurchaseOrder(hospital_id=user.hospital_id, order_number=f"PO-{datetime.now(timezone.utc):%y%m%d}-{uuid4().hex[:6].upper()}", vendor_name=payload.vendor_name.strip(), created_by=user.id)
    db.add(order)
    db.flush()
    for line in payload.lines:
        db.add(PurchaseOrderLine(order_id=order.id, **line.model_dump()))
    log_action(db, user, "procurement.order_created", "purchase_order", order.id, {"vendor": order.vendor_name, "line_count": len(payload.lines)})
    db.commit()
    return {"id": order.id, "order_number": order.order_number, "status": order.status}


@router.post("/procurement/orders/{order_id}/approve")
def approve_purchase_order(order_id: str, payload: PurchaseOrderApprove, user: User = Depends(require_roles(Role.STORE_MANAGER, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.confirm_approved:
        raise HTTPException(status_code=400, detail="Explicit purchase order approval is required.")
    order = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == order_id, PurchaseOrder.hospital_id == user.hospital_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found in this hospital.")
    if order.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft purchase orders can be approved.")
    if user.role == Role.STORE_MANAGER and user.id == order.created_by:
        raise HTTPException(status_code=403, detail="The store manager who created an order cannot approve it.")
    order.status = "approved"
    order.approved_by = user.id
    order.approved_at = datetime.now(timezone.utc)
    log_action(db, user, "procurement.order_approved", "purchase_order", order.id)
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/procurement/orders/{order_id}/lines/{line_id}/receive", status_code=201)
def receive_purchase_order_line(order_id: str, line_id: str, payload: PurchaseReceive, user: User = Depends(require_roles(*STORE)), db: Session = Depends(get_db)) -> dict[str, object]:
    if payload.expiry_date <= datetime.now(timezone.utc).date():
        raise HTTPException(status_code=400, detail="Expired or same-day medicine batches cannot be received into active stock.")
    order = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == order_id, PurchaseOrder.hospital_id == user.hospital_id).with_for_update())
    line = db.scalar(select(PurchaseOrderLine).where(PurchaseOrderLine.id == line_id, PurchaseOrderLine.order_id == order_id).with_for_update())
    if order is None or line is None:
        raise HTTPException(status_code=404, detail="Purchase order line not found in this hospital.")
    if order.status not in ("approved", "partially_received"):
        raise HTTPException(status_code=409, detail="Only an approved purchase order can be received.")
    remaining = line.quantity_ordered - line.quantity_received
    if payload.quantity > remaining:
        raise HTTPException(status_code=409, detail="Receipt quantity exceeds the outstanding purchase order quantity.")
    medicine = db.scalar(select(Medicine).where(Medicine.id == line.medicine_id, Medicine.hospital_id == user.hospital_id))
    if medicine is None:
        raise HTTPException(status_code=409, detail="The ordered medicine no longer exists in this hospital.")
    batch = MedicineBatch(hospital_id=user.hospital_id, medicine_id=medicine.id, batch_number=payload.batch_number, expiry_date=payload.expiry_date, quantity_received=payload.quantity, quantity_on_hand=payload.quantity, purchase_price_paise=line.unit_price_paise, sale_price_paise=medicine.unit_price_paise)
    db.add(batch)
    try:
        db.flush()
        db.add(StockMovement(hospital_id=user.hospital_id, batch_id=batch.id, quantity_delta=payload.quantity, movement_type="purchase_receipt", reference_id=order.id, reason=f"Received against {order.order_number}", created_by=user.id))
        line.quantity_received += payload.quantity
        all_lines = db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == order.id)).all()
        order.status = "received" if all(item.quantity_received >= item.quantity_ordered for item in all_lines) else "partially_received"
        log_action(db, user, "procurement.goods_received", "purchase_order", order.id, {"medicine_id": medicine.id, "batch_id": batch.id, "quantity": payload.quantity})
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="This batch number already exists or goods receipt could not be committed.") from error
    return {"order_id": order.id, "status": order.status, "batch_id": batch.id, "received_quantity": payload.quantity}


@router.get("/hr/staff")
def list_hr_staff(user: User = Depends(require_roles(*ADMIN, Role.HR_MANAGER)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    staff = db.scalars(select(User).where(User.hospital_id == user.hospital_id, User.active.is_(True)).order_by(User.full_name)).all()
    return [{"id": member.id, "full_name": member.full_name, "email": member.email, "phone": member.phone, "role": member.role.value, "department_id": member.department_id} for member in staff]


@router.get("/hr/attendance")
def list_attendance(shift_date: date | None = Query(default=None), user: User = Depends(require_roles(*ADMIN, Role.HR_MANAGER)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    statement = select(StaffAttendance).where(StaffAttendance.hospital_id == user.hospital_id)
    if shift_date:
        statement = statement.where(StaffAttendance.shift_date == shift_date)
    records = db.scalars(statement.order_by(StaffAttendance.shift_date.desc(), StaffAttendance.shift_code).limit(500)).all()
    return [{"id": item.id, "staff_id": item.staff_id, "staff_name": (db.get(User, item.staff_id).full_name if db.get(User, item.staff_id) else "Unknown"), "shift_date": item.shift_date, "shift_code": item.shift_code, "status": item.status, "check_in_at": item.check_in_at, "check_out_at": item.check_out_at, "notes": item.notes} for item in records]


@router.post("/hr/attendance", status_code=201)
def record_attendance(payload: AttendanceCreate, user: User = Depends(require_roles(*ADMIN, Role.HR_MANAGER)), db: Session = Depends(get_db)) -> dict[str, object]:
    staff = db.scalar(select(User).where(User.id == payload.staff_id, User.hospital_id == user.hospital_id, User.active.is_(True)))
    if staff is None:
        raise HTTPException(status_code=404, detail="Active staff member not found in this hospital.")
    record = StaffAttendance(hospital_id=user.hospital_id, recorded_by=user.id, **payload.model_dump())
    db.add(record)
    try:
        db.flush()
        log_action(db, user, "hr.attendance_recorded", "staff_attendance", record.id, {"staff_id": staff.id, "shift_date": payload.shift_date.isoformat(), "status": payload.status})
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Attendance already exists for this staff member and shift.") from error
    return {"id": record.id, "staff_id": staff.id, "status": record.status, "shift_date": record.shift_date}
