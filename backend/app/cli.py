import argparse
import getpass
import secrets
import string
from datetime import date

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from app.database import SessionLocal, engine
from app.models import Appointment, AppointmentStatus, Department, DoctorProfile, Hospital, Patient, Role, User
from app.security import hash_password


def create_admin() -> None:
    print("Create the first SmartCare hospital administrator. No default account is installed.")
    require_migrated_schema()
    name = input("Hospital name: ").strip()
    code = input("Hospital code (letters/numbers/hyphens): ").strip().upper()
    email = input("Administrator email: ").strip().lower()
    password = getpass.getpass("Password (12+ characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        raise SystemExit("Passwords did not match.")
    password_hash = hash_password(password)
    if not name or not code or not email:
        raise SystemExit("Hospital name, code and email are required.")
    with SessionLocal.begin() as db:
        if db.scalar(select(Hospital.id).where(Hospital.code == code)):
            raise SystemExit("Hospital code already exists.")
        hospital = Hospital(name=name, code=code, city=input("City (optional): ").strip())
        db.add(hospital)
        db.flush()
        db.add(User(hospital_id=hospital.id, full_name=input("Administrator name: ").strip() or "Hospital Administrator", email=email, phone="", password_hash=password_hash, role=Role.HOSPITAL_ADMIN))
    print("Administrator created. Sign in through the frontend or /docs.")


def seed_demo() -> None:
    require_migrated_schema()
    with SessionLocal.begin() as db:
        hospital = db.scalar(select(Hospital).where(Hospital.code == "DEMO-SC"))
        if hospital:
            print("Demo data already exists; no additional records were added.")
            return
        hospital = Hospital(name="SmartCare Demo Hospital (Fictional)", code="DEMO-SC", city="Pune", state="Maharashtra", demo=True)
        db.add(hospital)
        db.flush()
        department = Department(hospital_id=hospital.id, name="General Medicine", code="GEN")
        db.add(department)
        db.flush()
        alphabet = string.ascii_letters + string.digits + "!@#%"
        password = "".join(secrets.choice(alphabet) for _ in range(24))
        doctor = User(hospital_id=hospital.id, department_id=department.id, full_name="Dr. Asha Kulkarni (Fictional)", email="doctor@demo.example.com", phone="9000000001", password_hash=hash_password(password), role=Role.DOCTOR)
        db.add(doctor)
        db.flush()
        db.add(DoctorProfile(hospital_id=hospital.id, user_id=doctor.id, department_id=department.id, qualifications="MBBS (Demo)", registration_number="DEMO-REG-001", specialization="General Medicine", consultation_fee_paise=50000))
        patient = Patient(hospital_id=hospital.id, uhid="DEMO-SC-000001", full_name="Sample Patient (Fictional)", mobile="9000000002", age_years=36, gender="prefer_not_to_say", city="Pune", state="Maharashtra", demo_record=True)
        db.add(patient)
        db.flush()
        db.add(Appointment(hospital_id=hospital.id, patient_id=patient.id, department_id=department.id, doctor_id=doctor.id, service_date=date.today(), token_number=1, visit_type="walk_in", status=AppointmentStatus.WAITING, reason="Demo queue entry; fictional data."))
        db.add(User(hospital_id=hospital.id, full_name="Demo Administrator", email="admin@demo.example.com", phone="", password_hash=hash_password(password), role=Role.HOSPITAL_ADMIN))
    print("Fictional demo data created.")
    print("Demo admin: admin@demo.example.com")
    print("Demo doctor: doctor@demo.example.com")
    print(f"Temporary demo password (shown once): {password}")
    print("Change or remove these accounts before exposing the demo server to a network.")


def require_migrated_schema() -> None:
    expected = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    try:
        with engine.connect() as connection:
            current = connection.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception:
        current = None
    if current != expected:
        raise SystemExit("Database migrations are missing or outdated. Run `alembic upgrade head` from backend/ before creating accounts or demo records.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="smartcare")
    parser.add_argument("command", choices=["create-admin", "seed-demo"])
    command = parser.parse_args().command
    if command == "create-admin":
        create_admin()
    else:
        seed_demo()


if __name__ == "__main__":
    main()


