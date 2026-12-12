from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    AdmissionStatus,
    Bed,
    BedAllocation,
    BedStatus,
    Department,
    IPDAdmission,
    Invoice,
    Patient,
    Role,
    User,
    Ward,
)
from app.schemas import (
    AdmissionCreate,
    AdmissionPublic,
    AdmissionRelease,
    AdmissionTransfer,
    BedCreate,
    BedPublic,
    BedStatusUpdate,
    WardCreate,
    WardPublic,
    DischargeRequest,
    DischargeFinalize,
)
from app.services.audit import log_action
from app.models import new_id

router = APIRouter(prefix="/ipd", tags=["inpatient and beds"])
ADMIN = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)
ADMITTERS = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.NURSE)


@router.get("/wards", response_model=list[WardPublic])
def list_wards(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[Ward]:
    return list(db.scalars(select(Ward).where(Ward.hospital_id == user.hospital_id).order_by(Ward.name)))


@router.post("/wards", response_model=WardPublic, status_code=status.HTTP_201_CREATED)
def create_ward(payload: WardCreate, user: User = Depends(require_roles(*ADMIN)), db: Session = Depends(get_db)) -> Ward:
    ward = Ward(hospital_id=user.hospital_id, **payload.model_dump())
    db.add(ward)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="A ward with this name already exists.") from error
    db.refresh(ward)
    return ward


@router.get("/beds", response_model=list[BedPublic])
def list_beds(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[Bed]:
    return list(db.scalars(select(Bed).where(Bed.hospital_id == user.hospital_id).order_by(Bed.bed_number)))


@router.post("/beds", response_model=BedPublic, status_code=status.HTTP_201_CREATED)
def create_bed(payload: BedCreate, user: User = Depends(require_roles(*ADMIN)), db: Session = Depends(get_db)) -> Bed:
    ward = db.scalar(select(Ward).where(Ward.id == payload.ward_id, Ward.hospital_id == user.hospital_id))
    if not ward:
        raise HTTPException(status_code=404, detail="Ward not found in this hospital.")
    bed = Bed(hospital_id=user.hospital_id, **payload.model_dump())
    db.add(bed)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="A bed with this number already exists.") from error
    db.refresh(bed)
    return bed


@router.patch("/beds/{bed_id}/status", response_model=BedPublic)
def update_bed_status(
    bed_id: str,
    payload: BedStatusUpdate,
    user: User = Depends(require_roles(*ADMIN)),
    db: Session = Depends(get_db),
) -> Bed:
    bed = db.scalar(select(Bed).where(Bed.id == bed_id, Bed.hospital_id == user.hospital_id).with_for_update())
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")
    active_allocation = db.scalar(
        select(BedAllocation.id).where(BedAllocation.bed_id == bed.id, BedAllocation.released_at.is_(None))
    )
    if active_allocation:
        raise HTTPException(status_code=409, detail="Release or transfer the active admission before changing this bed.")
    if payload.status == BedStatus.OCCUPIED:
        raise HTTPException(status_code=400, detail="Beds become occupied only through the admission workflow.")
    bed.status = payload.status
    log_action(db, user, "ipd.bed_status_changed", "bed", bed.id, {"status": payload.status.value})
    db.commit()
    db.refresh(bed)
    return bed


@router.post("/admissions", response_model=AdmissionPublic, status_code=status.HTTP_201_CREATED)
def admit_patient(payload: AdmissionCreate, user: User = Depends(require_roles(*ADMITTERS)), db: Session = Depends(get_db)) -> IPDAdmission:
    patient = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.hospital_id == user.hospital_id))
    department = db.scalar(select(Department).where(Department.id == payload.department_id, Department.hospital_id == user.hospital_id))
    bed = db.scalar(select(Bed).where(Bed.id == payload.bed_id, Bed.hospital_id == user.hospital_id).with_for_update())
    if not patient or not department or not bed:
        raise HTTPException(status_code=404, detail="Patient, department or bed not found in this hospital.")
    if bed.status != BedStatus.AVAILABLE:
        raise HTTPException(status_code=409, detail="This bed is not available.")
    if payload.treating_doctor_id:
        doctor = db.scalar(select(User).where(User.id == payload.treating_doctor_id, User.hospital_id == user.hospital_id, User.role == Role.DOCTOR))
        if not doctor:
            raise HTTPException(status_code=404, detail="Treating doctor not found in this hospital.")
    # Compare-and-set plus the partial unique index protect against concurrent allocators.
    result = db.execute(
        Bed.__table__.update()
        .where(Bed.id == bed.id, Bed.hospital_id == user.hospital_id, Bed.status == BedStatus.AVAILABLE)
        .values(status=BedStatus.OCCUPIED)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="This bed was just allocated. Refresh the bed list.")
    admission_number = f"IP-{datetime.now(timezone.utc):%y%m%d}-{new_id()[:6].upper()}"
    admission = IPDAdmission(
        hospital_id=user.hospital_id,
        patient_id=patient.id,
        department_id=department.id,
        bed_id=bed.id,
        admission_number=admission_number,
        admission_reason=payload.admission_reason.strip(),
        provisional_diagnosis=payload.provisional_diagnosis.strip(),
        referring_doctor=payload.referring_doctor.strip(),
        treating_doctor_id=payload.treating_doctor_id,
        created_by=user.id,
    )
    db.add(admission)
    db.flush()
    db.add(BedAllocation(hospital_id=user.hospital_id, admission_id=admission.id, bed_id=bed.id))
    log_action(db, user, "ipd.admitted", "admission", admission.id, {"bed_id": bed.id})
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bed allocation conflict; no admission was saved.") from error
    db.refresh(admission)
    return admission


@router.get("/admissions", response_model=list[AdmissionPublic])
def list_admissions(user: User = Depends(require_roles(*tuple(Role))), db: Session = Depends(get_db)) -> list[IPDAdmission]:
    return list(db.scalars(select(IPDAdmission).where(IPDAdmission.hospital_id == user.hospital_id).order_by(IPDAdmission.admitted_at.desc())))


@router.post("/admissions/{admission_id}/release-bed", response_model=AdmissionPublic)
def release_bed(
    admission_id: str,
    payload: AdmissionRelease,
    user: User = Depends(require_roles(*ADMIN)),
    db: Session = Depends(get_db),
) -> IPDAdmission:
    admission = db.scalar(
        select(IPDAdmission)
        .where(IPDAdmission.id == admission_id, IPDAdmission.hospital_id == user.hospital_id)
        .with_for_update()
    )
    if admission is None or admission.status == AdmissionStatus.DISCHARGED or admission.bed_id is None:
        raise HTTPException(status_code=409, detail="This admission has no active bed allocation.")
    bed = db.scalar(select(Bed).where(Bed.id == admission.bed_id, Bed.hospital_id == user.hospital_id).with_for_update())
    allocation = db.scalar(
        select(BedAllocation)
        .where(BedAllocation.admission_id == admission.id, BedAllocation.released_at.is_(None))
        .with_for_update()
    )
    if not bed or not allocation:
        raise HTTPException(status_code=409, detail="Active bed allocation record is missing.")
    now = datetime.now(timezone.utc)
    allocation.released_at = now
    bed.status = BedStatus.CLEANING
    admission.bed_id = None
    log_action(db, user, "ipd.bed_released", "admission", admission.id, {"reason": payload.reason})
    db.commit()
    db.refresh(admission)
    return admission


@router.post("/admissions/{admission_id}/request-discharge")
def request_discharge(
    admission_id: str,
    payload: DischargeRequest,
    user: User = Depends(require_roles(Role.DOCTOR, *ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if not payload.clinician_confirmed:
        raise HTTPException(status_code=400, detail="Treating clinician confirmation is required before discharge planning.")
    admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == admission_id, IPDAdmission.hospital_id == user.hospital_id).with_for_update())
    if admission is None:
        raise HTTPException(status_code=404, detail="Admission not found in this hospital.")
    if admission.status != AdmissionStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="Only an active admission can enter discharge planning.")
    if user.role == Role.DOCTOR and admission.treating_doctor_id not in (None, user.id):
        raise HTTPException(status_code=403, detail="Only the assigned treating doctor can approve this discharge.")
    admission.status = AdmissionStatus.DISCHARGE_PLANNING
    admission.discharge_summary = payload.clinical_summary.strip()
    admission.discharge_approved_by = user.id
    admission.discharge_approved_at = datetime.now(timezone.utc)
    log_action(db, user, "ipd.discharge_requested", "admission", admission.id, {"clinical_summary_recorded": True})
    db.commit()
    return {"admission_id": admission.id, "status": admission.status.value, "clinical_clearance": True}


@router.post("/admissions/{admission_id}/discharge")
def finalize_discharge(
    admission_id: str,
    payload: DischargeFinalize,
    user: User = Depends(require_roles(*ADMIN, Role.BILLING_EXECUTIVE)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if not payload.billing_confirmed:
        raise HTTPException(status_code=400, detail="Authorized billing clearance confirmation is required.")
    admission = db.scalar(select(IPDAdmission).where(IPDAdmission.id == admission_id, IPDAdmission.hospital_id == user.hospital_id).with_for_update())
    if admission is None:
        raise HTTPException(status_code=404, detail="Admission not found in this hospital." )
    if admission.status != AdmissionStatus.DISCHARGE_PLANNING or admission.discharge_approved_at is None:
        raise HTTPException(status_code=409, detail="A treating clinician must approve discharge before billing can finalize it.")
    open_invoice = db.scalar(select(Invoice.id).where(Invoice.hospital_id == user.hospital_id, Invoice.admission_id == admission.id, Invoice.status != "paid").limit(1))
    if open_invoice:
        raise HTTPException(status_code=409, detail="Outstanding or unissued invoices remain for this admission.")
    now = datetime.now(timezone.utc)
    if admission.bed_id:
        bed = db.scalar(select(Bed).where(Bed.id == admission.bed_id, Bed.hospital_id == user.hospital_id).with_for_update())
        allocation = db.scalar(select(BedAllocation).where(BedAllocation.admission_id == admission.id, BedAllocation.bed_id == admission.bed_id, BedAllocation.released_at.is_(None)).with_for_update())
        if bed is None or allocation is None:
            raise HTTPException(status_code=409, detail="The active bed allocation is missing; discharge was not finalized.")
        allocation.released_at = now
        bed.status = BedStatus.CLEANING
        admission.bed_id = None
    admission.status = AdmissionStatus.DISCHARGED
    admission.discharged_at = now
    log_action(db, user, "ipd.discharged", "admission", admission.id, {"billing_clearance": True, "bed_released": True})
    db.commit()
    return {"admission_id": admission.id, "status": admission.status.value, "discharged_at": now}


@router.post("/admissions/{admission_id}/transfer", response_model=AdmissionPublic)
def transfer_bed(
    admission_id: str,
    payload: AdmissionTransfer,
    user: User = Depends(require_roles(*ADMITTERS)),
    db: Session = Depends(get_db),
) -> IPDAdmission:
    admission = db.scalar(
        select(IPDAdmission).where(IPDAdmission.id == admission_id, IPDAdmission.hospital_id == user.hospital_id).with_for_update()
    )
    if admission is None or admission.status not in (AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING):
        raise HTTPException(status_code=409, detail="Only an active admission can be transferred.")
    if admission.bed_id == payload.new_bed_id:
        raise HTTPException(status_code=400, detail="The patient already occupies this bed.")
    target = db.scalar(select(Bed).where(Bed.id == payload.new_bed_id, Bed.hospital_id == user.hospital_id).with_for_update())
    if target is None:
        raise HTTPException(status_code=404, detail="Target bed not found in this hospital.")
    result = db.execute(
        Bed.__table__.update()
        .where(Bed.id == target.id, Bed.hospital_id == user.hospital_id, Bed.status == BedStatus.AVAILABLE)
        .values(status=BedStatus.OCCUPIED)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Target bed was just allocated. Refresh the bed board.")
    previous_bed_id = admission.bed_id
    now = datetime.now(timezone.utc)
    if previous_bed_id:
        previous_bed = db.scalar(select(Bed).where(Bed.id == previous_bed_id, Bed.hospital_id == user.hospital_id).with_for_update())
        active_allocation = db.scalar(
            select(BedAllocation).where(BedAllocation.admission_id == admission.id, BedAllocation.bed_id == previous_bed_id, BedAllocation.released_at.is_(None)).with_for_update()
        )
        if not previous_bed or not active_allocation:
            db.rollback()
            raise HTTPException(status_code=409, detail="Current bed allocation record is missing.")
        previous_bed.status = BedStatus.CLEANING
        active_allocation.released_at = now
    admission.bed_id = target.id
    db.add(BedAllocation(hospital_id=user.hospital_id, admission_id=admission.id, bed_id=target.id, allocated_at=now))
    log_action(db, user, "ipd.bed_transferred", "admission", admission.id, {"from_bed_id": previous_bed_id, "to_bed_id": target.id, "reason": payload.reason})
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bed transfer conflict; no change was saved.") from error
    db.refresh(admission)
    return admission

