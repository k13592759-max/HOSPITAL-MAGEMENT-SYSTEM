from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import AdmissionStatus, IPDAdmission, Invoice, InvoiceLine, Patient, Payment, Role, User
from app.schemas import InvoiceCreate, InvoiceIssue, PaymentCreate
from app.services.audit import log_action

router = APIRouter(prefix="/billing", tags=["billing and payments"])
FINANCE = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.BILLING_EXECUTIVE, Role.ACCOUNTANT)


def invoice_view(db: Session, invoice: Invoice) -> dict[str, object]:
    patient = db.get(Patient, invoice.patient_id)
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(Payment.hospital_id == invoice.hospital_id, Payment.invoice_id == invoice.id)) or 0
    lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.id)).all()
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "patient_id": invoice.patient_id,
        "patient_name": patient.full_name if patient else "Unknown",
        "admission_id": invoice.admission_id,
        "status": invoice.status,
        "total_paise": invoice.total_paise,
        "paid_paise": int(paid),
        "balance_paise": max(0, invoice.total_paise - int(paid)),
        "created_at": invoice.created_at,
        "issued_at": invoice.issued_at,
        "lines": [{"id": line.id, "description": line.description, "quantity": line.quantity, "unit_amount_paise": line.unit_amount_paise, "line_total_paise": line.line_total_paise} for line in lines],
    }


@router.get("/invoices")
def list_invoices(user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    invoices = db.scalars(select(Invoice).where(Invoice.hospital_id == user.hospital_id).order_by(Invoice.created_at.desc()).limit(200)).all()
    return [invoice_view(db, invoice) for invoice in invoices]


@router.post("/invoices", status_code=201)
def create_invoice(payload: InvoiceCreate, user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> dict[str, object]:
    patient = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.hospital_id == user.hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found in this hospital.")
    if payload.admission_id:
        admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == payload.admission_id, IPDAdmission.hospital_id == user.hospital_id, IPDAdmission.patient_id == patient.id, IPDAdmission.status.in_([AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING])))
        if admission is None:
            raise HTTPException(status_code=404, detail="Active admission not found for this patient.")
    total = sum(line.quantity * line.unit_amount_paise for line in payload.lines)
    if total > 2_000_000_000:
        raise HTTPException(status_code=422, detail="Invoice total exceeds the supported amount.")
    invoice = Invoice(hospital_id=user.hospital_id, patient_id=patient.id, admission_id=payload.admission_id, invoice_number=f"SC-{datetime.now(timezone.utc):%y%m%d}-{uuid4().hex[:6].upper()}", total_paise=total, created_by=user.id)
    db.add(invoice)
    db.flush()
    for line in payload.lines:
        db.add(InvoiceLine(invoice_id=invoice.id, description=line.description.strip(), quantity=line.quantity, unit_amount_paise=line.unit_amount_paise, line_total_paise=line.quantity * line.unit_amount_paise))
    log_action(db, user, "billing.invoice_created", "invoice", invoice.id, {"total_paise": total, "status": invoice.status})
    db.commit()
    db.refresh(invoice)
    return invoice_view(db, invoice)


@router.post("/invoices/{invoice_id}/issue")
def issue_invoice(invoice_id: str, payload: InvoiceIssue, user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.confirm_reviewed:
        raise HTTPException(status_code=400, detail="A finance user must review the invoice before issuing it.")
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.hospital_id == user.hospital_id).with_for_update())
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found in this hospital.")
    if invoice.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft invoices can be issued.")
    invoice.status = "issued"
    invoice.issued_at = datetime.now(timezone.utc)
    log_action(db, user, "billing.invoice_issued", "invoice", invoice.id, {"total_paise": invoice.total_paise})
    db.commit()
    db.refresh(invoice)
    return invoice_view(db, invoice)


@router.post("/invoices/{invoice_id}/payments", status_code=201)
def receive_payment(invoice_id: str, payload: PaymentCreate, user: User = Depends(require_roles(*FINANCE)), db: Session = Depends(get_db)) -> dict[str, object]:
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.hospital_id == user.hospital_id).with_for_update())
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found in this hospital.")
    if invoice.status not in ("issued", "partially_paid"):
        raise HTTPException(status_code=409, detail="Payments can be recorded only against an issued invoice.")
    paid = int(db.scalar(select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(Payment.hospital_id == user.hospital_id, Payment.invoice_id == invoice.id)) or 0)
    if payload.amount_paise > invoice.total_paise - paid:
        raise HTTPException(status_code=409, detail="Payment exceeds the outstanding balance.")
    payment = Payment(hospital_id=user.hospital_id, invoice_id=invoice.id, amount_paise=payload.amount_paise, method=payload.method, reference=payload.reference.strip(), received_by=user.id)
    db.add(payment)
    db.flush()
    remaining = invoice.total_paise - paid - payload.amount_paise
    invoice.status = "paid" if remaining == 0 else "partially_paid"
    log_action(db, user, "billing.payment_received", "payment", payment.id, {"invoice_id": invoice.id, "amount_paise": payment.amount_paise, "method": payment.method})
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Payment was not recorded.") from error
    return {"payment_id": payment.id, "invoice_id": invoice.id, "amount_paise": payment.amount_paise, "balance_paise": remaining, "invoice_status": invoice.status}
