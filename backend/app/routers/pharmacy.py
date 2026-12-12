from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    AdmissionStatus, Appointment, Invoice, InvoiceLine, IPDAdmission, Medicine,
    MedicineBatch, Patient, Prescription, PrescriptionLine, Role, StockMovement, User,
)
from app.schemas import BatchCreate, BatchPublic, DispenseCreate, MedicineCreate, MedicinePublic, PrescriptionCreate
from app.services.audit import log_action

router = APIRouter(prefix="/pharmacy", tags=["pharmacy"])
ADMIN = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)
STOCK_STAFF = (*ADMIN, Role.PHARMACIST, Role.STORE_MANAGER)
CLINICAL = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.PHARMACIST)


@router.get("/medicines", response_model=list[MedicinePublic])
def list_medicines(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[Medicine]:
    return list(db.scalars(select(Medicine).where(Medicine.hospital_id == user.hospital_id).order_by(Medicine.name)))


@router.post("/medicines", response_model=MedicinePublic, status_code=201)
def create_medicine(payload: MedicineCreate, user: User = Depends(require_roles(*STOCK_STAFF)), db: Session = Depends(get_db)) -> Medicine:
    medicine = Medicine(hospital_id=user.hospital_id, **payload.model_dump())
    db.add(medicine)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="A medicine with this name and strength already exists.") from error
    db.refresh(medicine)
    log_action(db, user, "pharmacy.medicine_created", "medicine", medicine.id)
    db.commit()
    return medicine


@router.get("/inventory")
def inventory(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    medicines = db.scalars(select(Medicine).where(Medicine.hospital_id == user.hospital_id, Medicine.active.is_(True)).order_by(Medicine.name)).all()
    result: list[dict[str, object]] = []
    for medicine in medicines:
        batches = db.scalars(select(MedicineBatch).where(MedicineBatch.hospital_id == user.hospital_id, MedicineBatch.medicine_id == medicine.id).order_by(MedicineBatch.expiry_date, MedicineBatch.received_at)).all()
        result.append({
            "medicine_id": medicine.id,
            "name": medicine.name,
            "generic_name": medicine.generic_name,
            "strength": medicine.strength,
            "dosage_form": medicine.dosage_form,
            "reorder_level": medicine.reorder_level,
            "quantity_on_hand": sum(batch.quantity_on_hand for batch in batches),
            "batches": [BatchPublic.model_validate(batch).model_dump(mode="json") for batch in batches],
        })
    return result


@router.post("/batches", response_model=BatchPublic, status_code=201)
def receive_batch(payload: BatchCreate, user: User = Depends(require_roles(*STOCK_STAFF)), db: Session = Depends(get_db)) -> MedicineBatch:
    if payload.expiry_date <= datetime.now(timezone.utc).date():
        raise HTTPException(status_code=400, detail="Expired or same-day batches cannot be received into active stock.")
    medicine = db.scalar(select(Medicine).where(Medicine.id == payload.medicine_id, Medicine.hospital_id == user.hospital_id, Medicine.active.is_(True)))
    if medicine is None:
        raise HTTPException(status_code=404, detail="Medicine not found in this hospital.")
    batch = MedicineBatch(hospital_id=user.hospital_id, quantity_on_hand=payload.quantity_received, **payload.model_dump())
    db.add(batch)
    try:
        db.flush()
        db.add(StockMovement(hospital_id=user.hospital_id, batch_id=batch.id, quantity_delta=payload.quantity_received, movement_type="receipt", reason="supplier receipt", created_by=user.id))
        log_action(db, user, "pharmacy.batch_received", "medicine_batch", batch.id, {"medicine_id": medicine.id, "quantity": payload.quantity_received})
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Batch number already exists for this medicine or receipt could not be recorded.") from error
    db.refresh(batch)
    return batch


@router.get("/prescriptions")
def list_prescriptions(user: User = Depends(require_roles(*CLINICAL)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    statement = select(Prescription).where(Prescription.hospital_id == user.hospital_id).order_by(Prescription.created_at.desc()).limit(100)
    if user.role == Role.DOCTOR:
        statement = statement.where(Prescription.doctor_id == user.id)
    prescriptions = db.scalars(statement).all()
    result = []
    for prescription in prescriptions:
        patient = db.get(Patient, prescription.patient_id)
        lines = db.scalars(select(PrescriptionLine).where(PrescriptionLine.prescription_id == prescription.id)).all()
        line_data = []
        for line in lines:
            medicine = db.get(Medicine, line.medicine_id)
            line_data.append({"id": line.id, "medicine_id": line.medicine_id, "medicine_name": medicine.name if medicine else "Unavailable", "strength": medicine.strength if medicine else "", "dose": line.dose, "route": line.route, "frequency": line.frequency, "duration_days": line.duration_days, "quantity": line.quantity, "instructions": line.instructions})
        result.append({"id": prescription.id, "patient_id": prescription.patient_id, "patient_name": patient.full_name if patient else "Unknown", "uhid": patient.uhid if patient else "", "status": prescription.status, "created_at": prescription.created_at, "lines": line_data})
    return result


@router.post("/prescriptions", status_code=201)
def create_prescription(payload: PrescriptionCreate, user: User = Depends(require_roles(Role.DOCTOR)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.doctor_attested:
        raise HTTPException(status_code=400, detail="The prescribing doctor must explicitly attest this order.")
    patient = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.hospital_id == user.hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found in this hospital.")
    if payload.appointment_id:
        appointment = db.scalar(select(Appointment).where(Appointment.id == payload.appointment_id, Appointment.hospital_id == user.hospital_id, Appointment.patient_id == patient.id))
        if appointment is None:
            raise HTTPException(status_code=404, detail="Appointment not found for this patient.")
    if payload.admission_id:
        admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == payload.admission_id, IPDAdmission.hospital_id == user.hospital_id, IPDAdmission.patient_id == patient.id, IPDAdmission.status.in_([AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING])))
        if admission is None:
            raise HTTPException(status_code=404, detail="Active admission not found for this patient.")
    medicines = {medicine.id: medicine for medicine in db.scalars(select(Medicine).where(Medicine.hospital_id == user.hospital_id, Medicine.active.is_(True), Medicine.id.in_([line.medicine_id for line in payload.lines]))).all()}
    if any(line.medicine_id not in medicines for line in payload.lines):
        raise HTTPException(status_code=404, detail="One or more medicines are inactive or outside this hospital.")
    prescription = Prescription(hospital_id=user.hospital_id, patient_id=patient.id, appointment_id=payload.appointment_id, admission_id=payload.admission_id, doctor_id=user.id)
    db.add(prescription)
    db.flush()
    for line in payload.lines:
        db.add(PrescriptionLine(prescription_id=prescription.id, **line.model_dump()))
    log_action(db, user, "pharmacy.prescription_approved", "prescription", prescription.id, {"line_count": len(payload.lines)})
    db.commit()
    return {"id": prescription.id, "status": prescription.status, "patient_id": patient.id, "line_count": len(payload.lines)}


@router.post("/prescriptions/{prescription_id}/dispense")
def dispense(prescription_id: str, payload: DispenseCreate, user: User = Depends(require_roles(Role.PHARMACIST, *ADMIN)), db: Session = Depends(get_db)) -> dict[str, object]:
    if not payload.pharmacist_confirmed:
        raise HTTPException(status_code=400, detail="A pharmacist must explicitly confirm dispensing.")
    prescription = db.scalar(select(Prescription).where(Prescription.id == prescription_id, Prescription.hospital_id == user.hospital_id).with_for_update())
    if prescription is None:
        raise HTTPException(status_code=404, detail="Prescription not found in this hospital.")
    if prescription.status != "approved":
        raise HTTPException(status_code=409, detail="Only an approved, undispensed prescription can be dispensed.")
    lines = db.scalars(select(PrescriptionLine).where(PrescriptionLine.prescription_id == prescription.id)).all()
    invoice_lines: list[InvoiceLine] = []
    total = 0
    today = datetime.now(timezone.utc).date()
    for line in lines:
        batches = db.scalars(select(MedicineBatch).where(MedicineBatch.hospital_id == user.hospital_id, MedicineBatch.medicine_id == line.medicine_id, MedicineBatch.quantity_on_hand > 0, MedicineBatch.expiry_date > today).order_by(MedicineBatch.expiry_date, MedicineBatch.received_at).with_for_update()).all()
        remaining = line.quantity
        medicine = db.get(Medicine, line.medicine_id)
        if medicine is None:
            db.rollback()
            raise HTTPException(status_code=409, detail="Prescribed medicine is unavailable.")
        for batch in batches:
            take = min(remaining, batch.quantity_on_hand)
            if not take:
                continue
            result = db.execute(update(MedicineBatch).where(MedicineBatch.id == batch.id, MedicineBatch.hospital_id == user.hospital_id, MedicineBatch.quantity_on_hand >= take, MedicineBatch.expiry_date > today).values(quantity_on_hand=MedicineBatch.quantity_on_hand - take))
            if result.rowcount != 1:
                db.rollback()
                raise HTTPException(status_code=409, detail="Stock changed while dispensing. Refresh inventory before retrying.")
            db.add(StockMovement(hospital_id=user.hospital_id, batch_id=batch.id, quantity_delta=-take, movement_type="dispense", reference_id=prescription.id, reason="prescription dispense", created_by=user.id))
            amount = take * batch.sale_price_paise
            total += amount
            invoice_lines.append(InvoiceLine(description=f"{medicine.name} {medicine.strength} · batch {batch.batch_number}", quantity=take, unit_amount_paise=batch.sale_price_paise, line_total_paise=amount))
            remaining -= take
            if remaining == 0:
                break
        if remaining:
            db.rollback()
            raise HTTPException(status_code=409, detail=f"Insufficient unexpired stock for {medicine.name}; no stock was dispensed.")
    prescription.status = "dispensed"
    prescription.dispensed_at = datetime.now(timezone.utc)
    invoice = Invoice(hospital_id=user.hospital_id, patient_id=prescription.patient_id, admission_id=prescription.admission_id, invoice_number=f"RX-{datetime.now(timezone.utc):%y%m%d}-{uuid4().hex[:6].upper()}", status="issued", total_paise=total, created_by=user.id, issued_at=datetime.now(timezone.utc))
    db.add(invoice)
    db.flush()
    for invoice_line in invoice_lines:
        invoice_line.invoice_id = invoice.id
        db.add(invoice_line)
    log_action(db, user, "pharmacy.prescription_dispensed", "prescription", prescription.id, {"invoice_id": invoice.id, "total_paise": total})
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Dispensing could not be committed; stock and billing were rolled back.") from error
    return {"prescription_id": prescription.id, "status": prescription.status, "invoice_id": invoice.id, "invoice_number": invoice.invoice_number, "total_paise": total}
