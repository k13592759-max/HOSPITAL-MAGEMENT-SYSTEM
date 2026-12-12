from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    AdmissionStatus,
    IPDAdmission,
    MedicationAdministration,
    NursingNote,
    NursingTask,
    Patient,
    Role,
    User,
    VitalRecord,
)
from app.schemas import (
    MedicationAdministrationCreate,
    MedicationAdministrationPublic,
    NursingNoteCreate,
    NursingNotePublic,
    NursingTaskCreate,
    NursingTaskPublic,
    NursingTaskUpdate,
    VitalCreate,
    VitalPublic,
)
from app.services.audit import log_action

router = APIRouter(prefix="/nursing", tags=["nursing"])
CLINICAL = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE)
TASK_CREATORS = CLINICAL
MED_CONFIRMERS = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.PHARMACIST)


def check_patient_admission(db: Session, hospital_id: str, patient_id: str, admission_id: str | None) -> None:
    patient = db.scalar(select(Patient.id).where(Patient.id == patient_id, Patient.hospital_id == hospital_id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found in this hospital.")
    if admission_id:
        admission = db.scalar(
            select(IPDAdmission).where(
                IPDAdmission.id == admission_id,
                IPDAdmission.hospital_id == hospital_id,
                IPDAdmission.patient_id == patient_id,
            )
        )
        if admission is None or admission.status not in (AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING):
            raise HTTPException(status_code=404, detail="Active admission not found for this patient.")


@router.get("/queue")
def nursing_queue(user: User = Depends(require_roles(*CLINICAL)), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    admissions = db.scalars(
        select(IPDAdmission)
        .where(IPDAdmission.hospital_id == user.hospital_id, IPDAdmission.status.in_([AdmissionStatus.ACTIVE, AdmissionStatus.DISCHARGE_PLANNING]))
        .order_by(IPDAdmission.admitted_at)
    ).all()
    result: list[dict[str, object]] = []
    for admission in admissions:
        patient = db.get(Patient, admission.patient_id)
        if patient:
            result.append({"admission_id": admission.id, "admission_number": admission.admission_number, "patient_id": patient.id, "uhid": patient.uhid, "full_name": patient.full_name, "bed_id": admission.bed_id, "status": admission.status.value})
    return result


@router.get("/vitals", response_model=list[VitalPublic])
def get_vitals(
    patient_id: str = Query(min_length=1),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_roles(*CLINICAL)),
    db: Session = Depends(get_db),
) -> list[VitalRecord]:
    return list(db.scalars(select(VitalRecord).where(VitalRecord.hospital_id == user.hospital_id, VitalRecord.patient_id == patient_id).order_by(VitalRecord.recorded_at.desc()).limit(limit)))


@router.post("/vitals", response_model=VitalPublic, status_code=201)
def record_vitals(payload: VitalCreate, user: User = Depends(require_roles(*CLINICAL)), db: Session = Depends(get_db)) -> VitalRecord:
    check_patient_admission(db, user.hospital_id, payload.patient_id, payload.admission_id)
    record = VitalRecord(hospital_id=user.hospital_id, recorded_by=user.id, **payload.model_dump())
    db.add(record)
    db.flush()
    log_action(db, user, "nursing.vitals_recorded", "vital_record", record.id, {"patient_id": payload.patient_id, "admission_id": payload.admission_id})
    db.commit()
    db.refresh(record)
    return record


@router.get("/notes", response_model=list[NursingNotePublic])
def get_notes(
    patient_id: str = Query(min_length=1),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_roles(*CLINICAL)),
    db: Session = Depends(get_db),
) -> list[NursingNote]:
    return list(db.scalars(select(NursingNote).where(NursingNote.hospital_id == user.hospital_id, NursingNote.patient_id == patient_id).order_by(NursingNote.created_at.desc()).limit(limit)))


@router.post("/notes", response_model=NursingNotePublic, status_code=201)
def add_note(payload: NursingNoteCreate, user: User = Depends(require_roles(*CLINICAL)), db: Session = Depends(get_db)) -> NursingNote:
    check_patient_admission(db, user.hospital_id, payload.patient_id, payload.admission_id)
    record = NursingNote(hospital_id=user.hospital_id, author_id=user.id, **payload.model_dump())
    db.add(record)
    db.flush()
    log_action(db, user, "nursing.note_added", "nursing_note", record.id, {"patient_id": payload.patient_id})
    db.commit()
    db.refresh(record)
    return record


@router.get("/tasks", response_model=list[NursingTaskPublic])
def list_tasks(
    task_status: str = Query(default="pending", alias="status", pattern=r"^(pending|completed|cancelled|all)$"),
    user: User = Depends(require_roles(*CLINICAL)),
    db: Session = Depends(get_db),
) -> list[NursingTask]:
    statement = select(NursingTask).where(NursingTask.hospital_id == user.hospital_id)
    if task_status != "all":
        statement = statement.where(NursingTask.status == task_status)
    if user.role == Role.NURSE:
        statement = statement.where((NursingTask.assigned_to == user.id) | (NursingTask.assigned_to.is_(None)))
    return list(db.scalars(statement.order_by(NursingTask.due_at, NursingTask.title).limit(200)))


@router.post("/tasks", response_model=NursingTaskPublic, status_code=201)
def create_task(payload: NursingTaskCreate, user: User = Depends(require_roles(*TASK_CREATORS)), db: Session = Depends(get_db)) -> NursingTask:
    check_patient_admission(db, user.hospital_id, payload.patient_id, payload.admission_id)
    if payload.assigned_to:
        nurse = db.scalar(select(User).where(User.id == payload.assigned_to, User.hospital_id == user.hospital_id, User.role == Role.NURSE))
        if nurse is None:
            raise HTTPException(status_code=404, detail="Assigned nurse not found in this hospital.")
    task = NursingTask(hospital_id=user.hospital_id, created_by=user.id, **payload.model_dump())
    db.add(task)
    db.flush()
    log_action(db, user, "nursing.task_created", "nursing_task", task.id, {"patient_id": task.patient_id})
    db.commit()
    db.refresh(task)
    return task


@router.patch("/tasks/{task_id}", response_model=NursingTaskPublic)
def update_task(task_id: str, payload: NursingTaskUpdate, user: User = Depends(require_roles(*CLINICAL)), db: Session = Depends(get_db)) -> NursingTask:
    task = db.scalar(select(NursingTask).where(NursingTask.id == task_id, NursingTask.hospital_id == user.hospital_id).with_for_update())
    if task is None:
        raise HTTPException(status_code=404, detail="Nursing task not found.")
    if user.role == Role.NURSE and task.assigned_to not in (None, user.id):
        raise HTTPException(status_code=403, detail="This task is assigned to another nurse.")
    task.status = payload.status
    task.completed_by = user.id if payload.status == "completed" else None
    task.completed_at = datetime.now(timezone.utc) if payload.status == "completed" else None
    log_action(db, user, "nursing.task_updated", "nursing_task", task.id, {"status": task.status})
    db.commit()
    db.refresh(task)
    return task


@router.get("/medication-administrations", response_model=list[MedicationAdministrationPublic])
def list_medication_administrations(
    patient_id: str = Query(min_length=1),
    user: User = Depends(require_roles(*CLINICAL)),
    db: Session = Depends(get_db),
) -> list[MedicationAdministration]:
    return list(db.scalars(select(MedicationAdministration).where(MedicationAdministration.hospital_id == user.hospital_id, MedicationAdministration.patient_id == patient_id).order_by(MedicationAdministration.confirmed_at.desc()).limit(100)))


@router.post("/medication-administrations", response_model=MedicationAdministrationPublic, status_code=201)
def confirm_medication_administration(
    payload: MedicationAdministrationCreate,
    user: User = Depends(require_roles(*MED_CONFIRMERS)),
    db: Session = Depends(get_db),
) -> MedicationAdministration:
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="An authorized staff member must explicitly confirm the medication record.")
    check_patient_admission(db, user.hospital_id, payload.patient_id, payload.admission_id)
    record = MedicationAdministration(
        hospital_id=user.hospital_id,
        patient_id=payload.patient_id,
        admission_id=payload.admission_id,
        medication_label=payload.medication_label.strip(),
        dose_text=payload.dose_text.strip(),
        status=payload.status,
        reason=payload.reason.strip(),
        confirmed_by=user.id,
    )
    db.add(record)
    db.flush()
    log_action(db, user, "nursing.medication_confirmed", "medication_administration", record.id, {"patient_id": record.patient_id, "status": record.status})
    db.commit()
    db.refresh(record)
    return record

