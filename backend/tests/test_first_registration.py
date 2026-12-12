from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, build_engine, get_db
from app.main import app
from app.models import Hospital, User
from app.security import verify_password


@pytest.fixture
def empty_installation(tmp_path) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = build_engine(f"sqlite:///{(tmp_path / 'empty-installation.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, factory
    finally:
        client.close()
        app.dependency_overrides.clear()
        engine.dispose()


def clinic_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "organization_type": "clinic",
        "organization_name": "Green Valley Clinic",
        "organization_code": "GREEN-VALLEY",
        "clinic_type": "General Practice",
        "logo_url": "https://example.com/clinic-logo.png",
        "owner_name": "Dr. Clinic Owner",
        "doctor_name": "Dr. Clinic Owner",
        "medical_registration_number": "MCI-123456",
        "specialization": "General Practice",
        "clinic_mobile": "+91 98765 43210",
        "contact_number": "020-12345678",
        "address": "12 Green Road, Central Market",
        "city": "Pune",
        "state": "Maharashtra",
        "postal_code": "411001",
        "consultation_timings": "09:00-13:00, 17:00-20:00",
        "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
        "available_services": ["Consultation", "Vaccination", "Follow-up"],
        "enable_pharmacy": False,
        "enable_laboratory": True,
        "full_name": "Clinic Administrator",
        "email": "owner@example.com",
        "phone": "+91 98765 43210",
        "password": "clinic-admin-password-123",
        "terms_accepted": True,
    }
    payload.update(overrides)
    return payload


def test_clinic_registration_profile_hash_mobile_login_and_duplicate_handling(
    empty_installation: tuple[TestClient, sessionmaker[Session]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, factory = empty_installation
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()

    status = client.get("/api/auth/registration-status")
    assert status.status_code == 200
    assert status.json()["registration_open"] is True

    preflight = client.options(
        "/api/auth/registration-status",
        headers={
            "Origin": "http://127.0.0.1:5175",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://127.0.0.1:5175"

    registered = client.post("/api/auth/register", json=clinic_payload())
    assert registered.status_code == 201, registered.text
    body = registered.json()
    assert body["user"]["role"] == "hospital_admin"
    assert body["user"]["organization_type"] == "clinic"
    assert body["user"]["verified"] is False
    assert body["user"]["organization_features"]["laboratory"] is True
    assert body["user"]["organization_features"]["pharmacy"] is False
    assert body["access_token"]
    assert "password" not in registered.text
    assert "password_hash" not in registered.text

    with factory() as db:
        hospital = db.scalar(select(Hospital).where(Hospital.code == "GREEN-VALLEY"))
        account = db.scalar(select(User).where(User.hospital_id == hospital.id))
        assert hospital is not None and hospital.organization_type == "clinic"
        assert hospital.medical_registration_number == "MCI-123456"
        assert hospital.working_days == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        assert account is not None and account.verified is False
        assert account.terms_accepted_at is not None
        assert account.password_hash.startswith("$argon2")
        assert verify_password("clinic-admin-password-123", account.password_hash)

    email_login = client.post("/api/auth/login", json={"email": " OWNER@EXAMPLE.COM ", "password": "clinic-admin-password-123"})
    assert email_login.status_code == 200, email_login.text
    mobile_login = client.post("/api/auth/login", json={"mobile": "+91 98765 43210", "password": "clinic-admin-password-123"})
    assert mobile_login.status_code == 200, mobile_login.text
    invalid_password = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "wrong-password"})
    assert invalid_password.status_code == 401

    auth = {"Authorization": f"Bearer {body['access_token']}"}
    clinic_profile = client.get("/api/auth/hospital", headers=auth)
    assert clinic_profile.status_code == 200
    assert clinic_profile.json()["organization_type"] == "clinic"
    assert client.get("/api/billing/invoices", headers=auth).status_code == 200
    assert client.get("/api/ipd/admissions", headers=auth).status_code == 403
    blocked_ipd = client.get("/api/ipd/beds", headers=auth)
    assert blocked_ipd.status_code == 403

    duplicate_code = client.post("/api/auth/register", json=clinic_payload())
    assert duplicate_code.status_code == 409

    duplicate_email = client.post(
        "/api/setup/staff",
        headers=auth,
        json={"full_name": "Another User", "email": "owner@example.com", "phone": "9123456780", "password": "staff-account-password-123", "role": "receptionist"},
    )
    assert duplicate_email.status_code == 409
    duplicate_mobile = client.post(
        "/api/setup/staff",
        headers=auth,
        json={"full_name": "Another User", "email": "other@example.com", "phone": "9876543210", "password": "staff-account-password-123", "role": "receptionist"},
    )
    assert duplicate_mobile.status_code == 409


def test_registration_validation_and_initialized_installation_tenant_isolation(
    app_client: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    client = app_client["client"]
    assert client.get("/api/auth/registration-status").json()["registration_open"] is True

    invalid_mobile = client.post("/api/auth/register", json=clinic_payload(clinic_mobile="123"))
    assert invalid_mobile.status_code == 422
    missing_consent = client.post("/api/auth/register", json=clinic_payload(terms_accepted=False))
    assert missing_consent.status_code == 422
    invalid_pin = client.post("/api/auth/register", json=clinic_payload(postal_code="12345"))
    assert invalid_pin.status_code == 422

    registered = client.post("/api/auth/register", json=clinic_payload(organization_code="NEW-CLINIC"))
    assert registered.status_code == 201, registered.text
    body = registered.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/api/patients", headers=headers).json() == []
    other_patient_id = app_client["other_patient_id"]
    cross_tenant = client.get(f"/api/patients/{other_patient_id}", headers=headers)
    assert cross_tenant.status_code == 404


def test_same_login_in_two_workspaces_requires_workspace_code(
    empty_installation: tuple[TestClient, sessionmaker[Session]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = empty_installation
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    first = client.post("/api/auth/register", json=clinic_payload())
    assert first.status_code == 201, first.text
    second = client.post("/api/auth/register", json=clinic_payload(organization_name="Green Valley Annex", organization_code="GREEN-ANNEX"))
    assert second.status_code == 201, second.text

    ambiguous = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "clinic-admin-password-123"})
    assert ambiguous.status_code == 409
    assert ambiguous.json()["detail"]["code"] == "organization_required"
    chosen = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "clinic-admin-password-123", "organization_code": "GREEN-ANNEX"})
    assert chosen.status_code == 200
    assert chosen.json()["user"]["organization_name"] == "Green Valley Annex"
