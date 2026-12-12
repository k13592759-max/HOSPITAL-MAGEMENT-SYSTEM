from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import Department, DoctorProfile, Role, User
from app.schemas import DepartmentCreate, DepartmentPublic, StaffCreate, UserPublic
from app.security import hash_password

router = APIRouter(prefix="/setup", tags=["hospital setup"])


@router.get("/departments", response_model=list[DepartmentPublic])
def list_departments(user: User = Depends(require_roles(*Role)), db: Session = Depends(get_db)) -> list[Department]:
    return list(db.scalars(select(Department).where(Department.hospital_id == user.hospital_id, Department.active).order_by(Department.name)))


@router.post("/departments", response_model=DepartmentPublic, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    user: User = Depends(require_roles(Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)),
    db: Session = Depends(get_db),
) -> Department:
    department = Department(hospital_id=user.hospital_id, name=payload.name.strip(), code=payload.code.upper())
    db.add(department)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="A department with this code already exists.") from error
    db.refresh(department)
    return department


@router.get("/staff", response_model=list[UserPublic])
def list_staff(user: User = Depends(require_roles(*Role)), db: Session = Depends(get_db)) -> list[User]:
    return list(db.scalars(select(User).where(User.hospital_id == user.hospital_id).order_by(User.full_name)))


@router.post("/staff", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def create_staff(
    payload: StaffCreate,
    user: User = Depends(require_roles(Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)),
    db: Session = Depends(get_db),
) -> User:
    if payload.role == Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super admin accounts are created through the setup command.")
    if payload.department_id and db.scalar(
        select(Department.id).where(Department.id == payload.department_id, Department.hospital_id == user.hospital_id)
    ) is None:
        raise HTTPException(status_code=404, detail="Department not found in this hospital.")
    if db.scalar(select(User.id).where(User.hospital_id == user.hospital_id, User.email == str(payload.email).lower())):
        raise HTTPException(status_code=409, detail="A user with this email already exists in this organization.")
    if payload.phone and db.scalar(select(User.id).where(User.hospital_id == user.hospital_id, User.phone == payload.phone)):
        raise HTTPException(status_code=409, detail="A user with this mobile number already exists in this organization.")
    staff = User(
        hospital_id=user.hospital_id,
        department_id=payload.department_id,
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(staff)
    try:
        db.flush()
        if payload.role == Role.DOCTOR:
            db.add(
                DoctorProfile(
                    hospital_id=user.hospital_id,
                    user_id=staff.id,
                    department_id=payload.department_id,
                    qualifications=payload.qualifications,
                    registration_number=payload.registration_number,
                    specialization=payload.specialization,
                    consultation_fee_paise=payload.consultation_fee_paise,
                    working_hours=payload.working_hours,
                )
            )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="A user with this email, mobile or registration number already exists in this organization.") from error
    db.refresh(staff)
    return staff

