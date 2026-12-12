from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, build_engine, get_db
from app.main import app
from app.models import Department, Hospital, Patient, Role, User
from app.security import hash_password


@pytest.fixture
def app_client(tmp_path) -> Generator[dict[str, object], None, None]:
    db_url = f"sqlite:///{(tmp_path / 'smartcare-test.db').as_posix()}"
    test_engine = build_engine(db_url)
    Base.metadata.create_all(test_engine)
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    with factory.begin() as db:
        hospital = Hospital(name="Test Hospital", code="TEST", city="Pune")
        other_hospital = Hospital(name="Other Hospital", code="OTHER", city="Nashik")
        db.add_all([hospital, other_hospital])
        db.flush()
        department = Department(hospital_id=hospital.id, name="General Medicine", code="GEN")
        db.add(department)
        db.flush()
        admin = User(hospital_id=hospital.id, full_name="Test Admin", email="admin@example.com", password_hash=hash_password("test-admin-password-123"), role=Role.HOSPITAL_ADMIN)
        receptionist = User(hospital_id=hospital.id, full_name="Test Receptionist", email="front@example.com", password_hash=hash_password("test-front-password-123"), role=Role.RECEPTIONIST)
        nurse = User(hospital_id=hospital.id, full_name="Test Nurse", email="nurse@example.com", password_hash=hash_password("test-nurse-password-123"), role=Role.NURSE)
        doctor = User(hospital_id=hospital.id, department_id=department.id, full_name="Test Doctor", email="doctor@example.com", password_hash=hash_password("test-doctor-password-123"), role=Role.DOCTOR)
        pharmacist = User(hospital_id=hospital.id, full_name="Test Pharmacist", email="pharmacist@example.com", password_hash=hash_password("test-pharmacy-password-123"), role=Role.PHARMACIST)
        lab_technician = User(hospital_id=hospital.id, full_name="Test Lab Technician", email="lab@example.com", password_hash=hash_password("test-lab-password-123"), role=Role.LAB_TECHNICIAN)
        radiologist = User(hospital_id=hospital.id, full_name="Test Radiologist", email="radiology@example.com", password_hash=hash_password("test-radiology-password-123"), role=Role.RADIOLOGIST)
        ot_staff = User(hospital_id=hospital.id, full_name="Test OT Staff", email="ot@example.com", password_hash=hash_password("test-ot-password-123"), role=Role.OT_STAFF)
        hr_manager = User(hospital_id=hospital.id, full_name="Test HR Manager", email="hr@example.com", password_hash=hash_password("test-hr-password-123"), role=Role.HR_MANAGER)
        store_manager = User(hospital_id=hospital.id, full_name="Test Store Manager", email="store@example.com", password_hash=hash_password("test-store-password-123"), role=Role.STORE_MANAGER)
        billing = User(hospital_id=hospital.id, full_name="Test Billing", email="billing@example.com", password_hash=hash_password("test-billing-password-123"), role=Role.BILLING_EXECUTIVE)
        other_patient = Patient(hospital_id=other_hospital.id, uhid="OTHER-001", full_name="Other Tenant Patient", mobile="9999999990", gender="prefer_not_to_say")
        db.add_all([admin, receptionist, nurse, doctor, pharmacist, lab_technician, radiologist, ot_staff, hr_manager, store_manager, billing, other_patient])
        db.flush()
        context = {"hospital_id": hospital.id, "other_hospital_id": other_hospital.id, "department_id": department.id, "other_patient_id": other_patient.id, "nurse_id": nurse.id, "doctor_id": doctor.id, "pharmacist_id": pharmacist.id, "lab_technician_id": lab_technician.id, "radiologist_id": radiologist.id, "ot_staff_id": ot_staff.id, "hr_manager_id": hr_manager.id, "store_manager_id": store_manager.id, "billing_id": billing.id}

    def override_get_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    context["client"] = client
    try:
        yield context
    finally:
        client.close()
        app.dependency_overrides.clear()
        test_engine.dispose()


def login(client: TestClient, email: str = "admin@example.com", password: str = "test-admin-password-123") -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


