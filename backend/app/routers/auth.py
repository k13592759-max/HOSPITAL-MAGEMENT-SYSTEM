from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Hospital, Role, User
from app.schemas import FirstAdminRegistration, HospitalPublic, LoginRequest, LoginResponse, UserPublic
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/registration-status")
def registration_status() -> dict[str, object]:
    settings = get_settings()
    development = settings.app_env != "production"
    return {
        "registration_open": development,
        "verification_mode": "development_unverified" if development else "provider_not_configured",
    }


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def register_first_admin(
    payload: FirstAdminRegistration,
    db: Session = Depends(get_db),
) -> LoginResponse:
    settings = get_settings()
    if settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Self-registration is disabled until an email or SMS verification provider is configured.",
        )

    if payload.organization_type == "clinic" and not payload.phone:
        payload.phone = payload.clinic_mobile

    if payload.organization_type == "clinic":
        features = {
            "patients": True,
            "opd": True,
            "nursing": True,
            "billing": True,
            "pharmacy": payload.enable_pharmacy,
            "laboratory": payload.enable_laboratory,
            "ipd": False,
            "emergency": False,
            "radiology": False,
            "ot": False,
        }
    else:
        features = {
            "patients": True,
            "opd": True,
            "nursing": True,
            "billing": True,
            "pharmacy": True,
            "laboratory": True,
            "ipd": True,
            "emergency": True,
            "radiology": True,
            "ot": True,
        }

    password_hash = hash_password(payload.password)
    try:
        hospital = Hospital(
            name=payload.organization_name,
            code=payload.organization_code,
            organization_type=payload.organization_type,
            clinic_type=payload.clinic_type,
            logo_url=payload.logo_url,
            owner_name=payload.owner_name,
            doctor_name=payload.doctor_name,
            medical_registration_number=payload.medical_registration_number,
            specialization=payload.specialization,
            mobile=payload.clinic_mobile,
            email=str(payload.email).lower(),
            address=payload.address,
            city=payload.city,
            state=payload.state,
            postal_code=payload.postal_code,
            consultation_timings=payload.consultation_timings,
            working_days=payload.working_days,
            available_services=payload.available_services,
            contact_number=payload.contact_number,
            features=features,
        )
        db.add(hospital)
        db.flush()
        user = User(
            hospital_id=hospital.id,
            full_name=payload.full_name,
            email=str(payload.email).lower(),
            phone=payload.phone,
            password_hash=password_hash,
            role=Role.HOSPITAL_ADMIN,
            verified=False,
            terms_accepted_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()
        db.commit()
        db.refresh(user)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This organization code or login identifier is already registered. Check the details or use the sign-in page.",
        ) from error

    token = create_access_token(user.id, user.hospital_id, user.role.value)
    return LoginResponse(access_token=token, user=UserPublic.model_validate(user))


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    statement = select(User).join(Hospital, Hospital.id == User.hospital_id)
    if "@" in payload.identifier:
        statement = statement.where(User.email == payload.identifier)
    else:
        statement = statement.where(User.phone == payload.identifier)
    if payload.organization_code:
        statement = statement.where(Hospital.code == payload.organization_code)

    candidates = list(db.scalars(statement))
    matching = [user for user in candidates if user.active and verify_password(payload.password, user.password_hash)]
    if not matching:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect.")
    if len(matching) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "organization_required", "message": "This login is used in multiple workspaces. Enter your clinic or hospital code and try again."},
        )
    user = matching[0]
    if get_settings().app_env == "production" and not user.verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verify your email or mobile before signing in.")
    token = create_access_token(user.id, user.hospital_id, user.role.value)
    return LoginResponse(access_token=token, user=UserPublic.model_validate(user))


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)) -> UserPublic:
    return UserPublic.model_validate(user)


@router.get("/hospital", response_model=HospitalPublic)
def current_hospital(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> HospitalPublic:
    hospital = db.get(Hospital, user.hospital_id)
    if hospital is None:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    return HospitalPublic.model_validate(hospital)

